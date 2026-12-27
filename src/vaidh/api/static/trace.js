// How a request ran. Everything here is read from the stored trace.
import { dates, el, nice, plural, seconds, source, title, when } from "./dom.js";
import { fold, ledger, liveStatus, metricRow, statusTag, tag } from "./ui.js";

const AGENT = { orchestrator: "Orchestrator", matter_analyst: "Matter analyst", legal_researcher: "Legal researcher", evidence_verifier: "Evidence verifier", drafter: "Drafter", answerer: "Answerer", coordinator: "Coordinator", matter_watcher: "Matter watcher", context_engine: "Context engine", disclosure_guard: "Disclosure guard", learner: "Learner" };
export const agentName = (id) => AGENT[id] || title(id);
/** Who is responsible for each part of a plan, and what for. */
const PART = {
  matter_facts: ["Matter analyst", "Reads the file and records each side's facts"], legal_research: ["Legal researcher", "Searches judgments and has each claim checked"], check_passage: ["Evidence verifier", "Opens an offered passage and tests it"],
  draft_brief: ["Drafter", "Writes the brief from checked parts"], track_followups: ["Coordinator", "Lists who promised what"], answer_question: ["Answerer", "Answers from remembered facts"], prepare_reminder: ["Matter watcher", "Prepares a reminder for approval"],
  record_approval: ["Coordinator", "Records a person's approval"], execute_action: ["Coordinator", "Saves the approved action once"], check_status: ["Coordinator", "Reads the ledger of saved actions"], client_status: ["Coordinator", "Lists what this person still owes"],
  open_artifact: ["Coordinator", "Opens a saved draft or note"], review_changes: ["Matter watcher", "Reports what changed and what was saved"],
};
const DID = { estimate: "Sized the request", route: "Chose how to run it", plan: "Planned the steps", enquiry_plan: "Split the question into issues", check_claim: "Checked a claim against its passage", check_offered_passage: "Checked the offered passage", investigation_done: "Finished the research", process_document: "Read a document", check_extraction: "Checked the extracted facts", finish: "Put the answer together", replan: "Planned again after new input", lesson: "Recorded a lesson", blocked: "Blocked a disclosure",
  "tool:search_judgments": "Searched the judgments", "tool:find_passages": "Looked for passages", "tool:follow_citations": "Followed citations", "tool:list_matter_documents": "Listed the matter's documents", "tool:read_matter_document": "Read a matter document", "tool:recall_memory": "Recalled facts", "tool:check_receipt": "Checked a receipt" };
export const did = (action) => DID[action] || (action.startsWith("step:") ? `Completed: ${nice(action.slice(5))}` : title(action.replace(/^tool:/, "")));
const parse = (text) => { try { return JSON.parse(text); } catch { return null; } };  // long outputs are cut when stored

/** Steps that wait for the same earlier work share a column. */
export function planLevels(steps) {
  const depth = {};
  const find = (step) => (depth[step.id] ??= step.depends_on.length ? 1 + Math.max(...step.depends_on.map((d) => { const s = steps.find((x) => x.id === d); return s ? find(s) : 0; })) : 0);
  steps.forEach(find);
  const levels = [];
  for (const s of steps) (levels[depth[s.id]] ??= []).push(s);
  return levels.filter(Boolean);
}

function drawLinks(graph, links) {
  const svg = graph.querySelector("svg"), box = graph.getBoundingClientRect();
  if (!box.width || getComputedStyle(svg).display === "none") return;
  svg.replaceChildren(...links.map(([from, to]) => {
    const a = graph.querySelector(`[data-id="${from}"]`).getBoundingClientRect(), b = graph.querySelector(`[data-id="${to}"]`).getBoundingClientRect();
    const x1 = a.right - box.left, y1 = a.top + a.height / 2 - box.top, x2 = b.left - box.left, y2 = b.top + b.height / 2 - box.top, mid = Math.max(x1 + 8, x2 - 20);
    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute("d", `M${x1} ${y1}H${mid}V${y2}H${x2}`);
    return path;
  }));
}

function planGraph(plan, steps, route, status) {
  const levels = planLevels(plan), record = (id) => steps.findLast((s) => s.action === `step:${id}`), ids = new Set(plan.map((p) => p.id));
  const links = plan.flatMap((p) => { const before = p.depends_on.filter((d) => ids.has(d)); return before.length ? before.map((d) => [d, p.id]) : [["request", p.id]]; });
  const needed = new Set(plan.flatMap((p) => p.depends_on));
  for (const p of plan) if (!needed.has(p.id)) links.push([p.id, "answer"]);
  const node = (p) => {
    const done = record(p.id), [agent, job] = PART[p.capability] || [title(p.capability), ""];
    return el("div", { className: `node ${done?.status === "error" ? "error" : ""}`, "data-id": p.id }, el("b", {}, title(p.capability)), el("span", { className: "meta" }, `${agent}. ${job}.`),
      p.depends_on.length ? el("span", { className: "meta" }, `Waits for ${p.depends_on.map(nice).join(" and ")}.`) : null, done ? tag(done.status === "ok" ? seconds(done.latency_ms) : nice(done.status), done.status === "ok" ? "good" : "bad") : tag("Not reached", ""));
  };
  const end = (id, name, text) => el("div", { className: "level" }, el("div", { className: "node end", "data-id": id }, el("b", {}, name), el("span", { className: "meta" }, text)));
  const graph = el("div", { className: "graph" }, end("request", "Request", route?.planned_by ? `Planned by ${nice(route.planned_by).replace("+", " and ")}` : "Received"), levels.map((l) => el("div", { className: "level" }, l.map(node))), end("answer", "Answer", status === "running" ? "Being prepared" : "Combined from the parts before it"));
  graph.prepend(document.createElementNS("http://www.w3.org/2000/svg", "svg"));
  graph.firstChild.setAttribute("aria-hidden", "true");
  new ResizeObserver(() => drawLinks(graph, links)).observe(graph);
  return graph;
}

/** One lane for each agent. A pale bar is a whole part of the plan, a solid one is a single recorded step. */
function timeline(steps) {
  const timed = steps.filter((s) => s.action !== "finish");
  if (!timed.length) return null;
  const start = Math.min(...timed.map((s) => s.started_at)), span = Math.max(0.001, Math.max(...timed.map((s) => s.started_at + (s.latency_ms || 0) / 1000)) - start), at = (v) => Math.min(100, (v / span) * 100);
  const lanes = {};
  for (const s of timed) {
    const part = s.action.startsWith("step:") && PART[s.action.slice(5)];
    (lanes[part ? part[0] : agentName(s.agent_name)] ??= []).push([s, Boolean(part)]);
  }
  return [el("div", { className: "lanes", "aria-hidden": "true" }, Object.entries(lanes).map(([name, list]) => [el("span", {}, name),
    el("div", { className: "lane" }, list.sort((a, b) => b[1] - a[1]).map(([s, whole]) => el("i", { className: `${whole ? "whole" : ""} ${s.status}`, title: `${did(s.action)}, ${seconds(s.latency_ms)}`, style: `left:min(${at(s.started_at - start)}%, 100% - 3px);width:${at((s.latency_ms || 0) / 1000)}%` })))]),
    el("span"), el("div", { className: "axis" }, el("span", {}, "0"), el("span", {}, seconds(span * 500)), el("span", {}, seconds(span * 1000)))),
  el("p", { className: "meta" }, "A pale bar is a whole part of the plan. A solid mark is one recorded step. The list below has the same information.")];
}

const stepRow = (s) => el("details", { className: "step-row" }, el("summary", {}, el("span", { className: "id" }, s.step_index), el("span", { className: "who-did" }, agentName(s.agent_name)), el("b", {}, did(s.action)), s.status === "ok" ? el("span", { className: "meta" }, s.latency_ms ? seconds(s.latency_ms) : "") : tag(nice(s.status), "bad")),
  el("pre", { tabIndex: 0, role: "region", "aria-label": `Record of step ${s.step_index}` }, [`action: ${s.action}`, s.input && `input: ${JSON.stringify(s.input, null, 1)}`, s.output && s.output !== "null" && `output: ${s.output}`, s.error && `error: ${s.error}`].filter(Boolean).join("\n\n")));

export function runView({ request, response, metrics, steps }, lessons) {
  const read = (action) => parse(steps.find((s) => s.action === action)?.output), plan = read("plan")?.steps || response?.plan || [], route = read("route"), status = liveStatus(request);
  const recalled = (read("estimate")?.lessons || []).map((id) => lessons.find((l) => l.id === id)).filter(Boolean), memory = response?.memory_used || [], counted = Object.values(metrics).filter((m) => m?.name && m.value !== null);
  const facts = [["Size", request.complexity && title(request.complexity.toLowerCase())], ["Order", request.route_mode ? { PARALLEL: "In parallel where possible", SEQUENTIAL: "One after another", SINGLE_AGENT: "Single agent" }[request.route_mode] : null], ["Model", response?.usage.models.join(", ")],
    ["Model calls", request.model_calls], ["Tool calls", request.tool_calls], ["Tokens", request.tokens_used?.toLocaleString("en-GB")], ["Time", request.latency_ms ? seconds(request.latency_ms) : null]].filter(([, v]) => v !== null && v !== undefined && v !== "");
  return [
    el("p", {}, statusTag(status), el("span", { className: "meta" }, ` ${when(request.created_at)} `), el("span", { className: "id" }, request.id)),
    el("p", { className: "asked" }, request.query),
    response ? el("p", {}, el("a", { href: `#research/${request.id}` }, "Read the answer and its evidence")) : null,
    el("dl", { className: "facts-line" }, facts.map(([k, v]) => el("div", {}, el("dt", {}, k), el("dd", {}, v)))),
    el("h2", {}, "Plan"),
    plan.length ? [planGraph(plan, steps, route, status), fold("Why each part was chosen", el("ul", {}, plan.map((p) => el("li", {}, `${title(p.capability)}: ${p.reason || "no reason recorded"}`))))] : el("p", { className: "lead" }, "There was no plan. One agent chose each step as it went."),
    el("h2", {}, "Over time"), timeline(steps),
    el("h2", {}, `Every recorded step (${steps.length})`), el("div", {}, steps.map(stepRow)),
    memory.length || recalled.length ? [el("h2", {}, "Context it was given"), memory.length ? fold(plural(memory.length, "remembered fact"), el("dl", { className: "ledger" }, ledger(memory.map((m) => [nice(m.key), dates(m.content), source(m.source)])))) : null,
      recalled.length ? fold(`${plural(recalled.length, "lesson")} from earlier work`, el("ul", {}, recalled.map((l) => el("li", {}, l.content)))) : null] : null,
    status === "running" || !counted.length ? null : [el("h2", {}, "Measured on this run"), counted.map(metricRow), el("p", { className: "meta" }, `No other matter's private codes in the answer: ${metrics.matter_isolation_pass ? "confirmed" : "failed"}.`)],
  ].flat(Infinity).filter(Boolean);
}

/** The steps saved so far by a request that is still running. */
export function progressView(steps, since) {
  const main = steps.filter((s) => !["check_extraction"].includes(s.action)).slice(-7);
  return el("div", { className: "live" }, el("p", {}, tag("Running", ""), ` ${plural(steps.length, "step")} recorded in ${seconds(Date.now() - since)}.`),
    el("ol", {}, main.map((s) => el("li", {}, el("span", {}, did(s.action)), el("span", { className: "meta" }, agentName(s.agent_name))))));
}
