// One loader for each page. Every value comes from the API.
import { $, dates, el, factName, flat, nice, plural, seconds, source, title, when } from "./dom.js";
import { api, busy, me, PersonChanged, personName, post, state, toast } from "./api.js";
import { answerView } from "./answer.js";
import { loadChallenge } from "./challenge.js";
import { accountsView, actionGroup, actionName, actionView, alertView, changesView, OLD, showDocument, why } from "./records.js";
import { progressView, runView } from "./trace.js";
import { confirmed, empty, fold, ledger, liveStatus, metricRow, quote, share, shortened, skeleton, statusTag, statusWords, table, tag } from "./ui.js";

const matterId = () => me().matters[0];
const put = (selector, ...content) => $(selector).replaceChildren(...content.flat(Infinity).filter((x) => x !== null && x !== undefined && x !== false));
/** Shown only the first time, so that a reload does not flicker. */
const waiting = (...selectors) => selectors.forEach((s) => { if (!$(s).hasChildNodes()) put(s, skeleton()); });

export async function showPending() {
  const n = await api("/api/v1/approvals").then((rows) => rows.filter((a) => a.status === "pending").length).catch((e) => (e instanceof PersonChanged ? null : 0));
  if (n === null) return;  // the new person's own count is on its way
  $("#pending").replaceChildren(String(n), el("span", { className: "sr" }, " waiting"));
  $("#pending").hidden = !n;
}

// ---------------------------------------------------------------- overview

const runTable = (rows) => table("Runs", [
  { label: "Question", full: true, cell: (r) => el("a", { href: `#runs/${r.id}` }, shortened(r.query, 110)) },
  { label: "Result", cell: (r) => statusTag(liveStatus(r)) },
  { label: "Model calls", num: true, cell: (r) => r.model_calls ?? "" },
  { label: "Time", num: true, cell: (r) => (r.latency_ms ? seconds(r.latency_ms) : "") },
  { label: "Asked", num: true, cell: (r) => when(r.created_at) }], rows);

async function loadOverview() {
  waiting("#ov-attention", "#ov-runs");
  const [m, actions, requests, flows, story] = await Promise.all([api(`/api/v1/matters/${matterId()}`), api("/api/v1/approvals"), api("/api/v1/requests"), api("/api/v1/workflows"), api("/api/v1/story")]);
  const facts = m.memories, now = facts.filter((f) => f.status === "active"), hearing = now.find((f) => f.key === "hearing"), last = story.past.at(-1);
  $("#hero-title").textContent = m.matter.title;
  $("#hero-state").textContent = `${title(m.matter.status)} matter. ${hearing ? `Hearing on ${dates(hearing.content)}, from the ${source(hearing.source).toLowerCase()}.` : "No confirmed hearing date is on record."}${last ? ` The file runs to ${dates(last.at).split(",")[0]}.` : ""}`;
  const pick = (g) => actions.filter((a) => actionGroup(a) === g), item = (words, note, href, link) => el("li", {}, el("div", {}, el("b", {}, words), el("span", { className: "meta" }, note)), el("a", { className: "button", href }, link));
  const unread = m.events.filter((e) => !e.processed), stuck = flows.filter((w) => ["RUNNING", "PENDING", "FAILED"].includes(w.status)), check = requests.filter((r) => r.status === "needs_check");
  const items = [
    ...pick("waiting").map((a) => item(actionName(a), a.payload.remind_at ? `Proposed for ${dates(a.payload.remind_at)}` : why(a) || "Proposed by the review of the file", "#decisions", me().may_approve ? "Decide" : "View")),
    ...pick("question").map((a) => item(actionName(a), a.payload.question || "Needs an answer from a person", "#decisions", "View")),
    ...stuck.map((w) => item(title(w.workflow_type), `Stopped at ${nice(w.steps[w.current_step]?.name || "the last step")}`, "#decisions", "View")),
    ...check.slice(0, 1).map((r) => item("A save was not confirmed", "The action was sent but no confirmation came back. Its receipt is in Decisions if it was saved.", `#runs/${r.id}`, "See the run")),
    unread.length ? item(`${plural(unread.length, "document")} not reviewed yet`, unread.map((e) => source(e.source_ref)).join("; "), "#matter", "Open") : null];
  put("#ov-attention", items.some(Boolean) ? el("ul", { className: "attention" }, items) : empty(requests.length ? "Nothing is waiting for a person." : ["Nothing has happened in this matter yet. ", el("a", { href: "#research" }, "Ask the first question"), " or ", el("a", { href: "#matter" }, "play the first event"), "."]));
  put("#ov-changes", changesView(facts));
  put("#ov-record", ledger([
    ["Documents", m.documents.length, `${plural(m.documents.filter((d) => d.supersedes).length, "of them replaces", "of them replace")} an earlier version`],
    ["Current facts", now.length, `${facts.filter((f) => OLD.includes(f.status)).length} replaced, ${facts.filter((f) => f.status === "unconfirmed").length} unconfirmed`],
    ["Actions saved", pick("saved").length, `${pick("waiting").length} waiting for a decision`], ["Your questions", requests.length], ["Timeline", `${story.cursor} of ${story.total}`, "events played"]]));
  put("#ov-runs", requests.length ? runTable(requests.slice(0, 6)) : empty("No runs yet. Each question you ask appears here with its result."));
}

// ---------------------------------------------------------------- matter file

const eventKind = (type) => (type === "add_documents" ? "doc" : /fault|restart/.test(type) ? "fault" : "done");

function showStory(story) {
  const last = story.past.at(-1);
  $("#story-pos").textContent = last ? `Event ${story.cursor} of ${story.total}. The matter is now at ${dates(last.at)}.` : `Nothing has happened yet. ${story.total} events are waiting.`;
  put("#events", Array.from({ length: story.total }, (_, i) => {
    const e = story.past[i], words = e && `${e.event_id}: ${e.type === "add_documents" ? e.documents.map(source).join("; ") || "a document you may not read" : e.request_id ? `request ${e.request_id}` : nice(e.type)}`;
    return e ? el("li", { className: eventKind(e.type), title: words }, el("span", { className: "sr" }, words)) : el("li", { "aria-hidden": "true" });
  }));
  $("#next").disabled = story.cursor >= story.total;
}

export async function loadMatter(wanted) {
  waiting("#doc", "#board");
  const [story, matter] = await Promise.all([api("/api/v1/story"), api(`/api/v1/matters/${matterId()}`)]);
  const facts = matter.memories, docs = matter.documents;
  showStory(story);
  put("#changes", changesView(facts));
  put("#board", accountsView(facts));
  put("#docs", docs.map((d) => {
    const b = el("button", { type: "button" }, source(d.doc_id), el("span", { className: "meta" }, `Version ${d.version.replace(/^v/, "")}`));
    b.onclick = () => { showDocument(d, facts, b); history.replaceState(null, "", `#matter/${d.doc_id}`); if (innerWidth <= 720) { $("#doc").focus({ preventScroll: true }); $("#doc").scrollIntoView(); } };
    return el("li", {}, b);
  }));
  const asked = docs.findIndex((d) => d.doc_id === wanted), first = asked >= 0 ? asked : docs.findIndex((d) => d.supersedes), at = Math.max(0, first);
  if (docs.length) showDocument(docs[at], facts, $("#docs").children[at].firstChild);
  else put("#doc", empty("This person cannot open any document in this matter."));
  if (wanted && asked < 0) $("#doc").prepend(el("div", { className: "problem" }, `There is no document named ${wanted} that this person can open.`));
  const fill = (id, rows, view, none) => put(id, rows.length ? rows.map((r) => el("li", {}, view(r))) : el("li", { className: "meta" }, none));
  fill("#alerts", matter.alerts, alertView, "None yet. New documents are reviewed as you play the events.");
  fill("#calendar", matter.calendar, (c) => [el("div", {}, c.title), el("div", { className: "meta" }, `${dates(c.at)}${c.owner ? `, ${personName(c.owner)}` : ""}`)], "Nothing scheduled.");
  fill("#tasks", matter.tasks, (t) => [el("div", {}, title(t.title)), el("div", { className: "meta" }, [t.owner && personName(t.owner), t.due && `due ${dates(t.due)}`].filter(Boolean).join(", "))], "No tasks.");
}

// ---------------------------------------------------------------- research

const STARTERS = {
  A: ["Prepare a brief on the disputed no-dues certificate with useful judgments and missing evidence.", "Did Horizon pay in full?", "What invoice amount does Aster claim?"],
  B: ["What invoice amount does Coastal claim?"],
};

export async function loadHistory() {
  const requests = await api("/api/v1/requests");
  put("#history", requests.length ? requests.slice(0, 10).map((r) => el("li", {}, el("a", { href: `#research/${r.id}` }, shortened(r.query)), el("div", { className: "meta" }, statusTag(liveStatus(r)), r.latency_ms ? ` ${seconds(r.latency_ms)}` : ""))) : el("li", { className: "meta" }, "No questions yet."));
  return requests;
}

/** Shows the saved steps of a running request until `ended()` is true. */
export async function follow(find, ended) {
  const since = Date.now();
  while (!ended()) {
    try {
      const id = await find();
      if (id && !ended()) {
        const t = await api(`/api/v1/traces/${id}`);
        if (ended() || liveStatus(t.request) !== "running") break;
        put("#live", progressView(t.steps, new Date(t.request.created_at)));
      } else if (!ended()) put("#live", el("div", { className: "live" }, tag("Waiting to start", ""), ` ${Math.round((Date.now() - since) / 1000)} s. VAIDH handles one request at a time.`));
    } catch (e) { if (e instanceof PersonChanged) break; }  // the request itself reports a lost connection
    await new Promise((r) => setTimeout(r, 1200));
  }
  put("#live");
}

let following = null;
async function loadResearch(id) {
  put("#starters", (STARTERS[matterId()] || []).map((q) => el("button", { type: "button", onclick: () => { $("#q").value = q; $("#q").removeAttribute("aria-invalid"); $("#q").focus(); } }, q)));
  const requests = await loadHistory();
  if (id) await openAnswer(id);
  else if (!$("#answer").hasChildNodes() && !$("#live").hasChildNodes()) put("#answer", empty("Answers appear here. Each finding is shown beside the exact words of the judgment it rests on."));
  const left = requests.find((r) => liveStatus(r) === "running");  // the page was reloaded while a request was running
  if (left && !asking && following !== left.id) {
    following = left.id;
    const actor = state.actor;
    if (id !== left.id) put("#answer");
    follow(() => left.id, () => asking || state.actor !== actor).then(async () => {
      following = null;
      if (asking || state.actor !== actor || !location.hash.startsWith("#research")) return;
      await loadHistory();
      if (!location.hash.includes("/") || location.hash.endsWith(left.id)) { await openAnswer(left.id); history.replaceState(null, "", `#research/${left.id}`); }
    }).catch(() => {});
  }
}

let asking = false;
export const setAsking = (value) => { asking = value; };

export async function openAnswer(id) {
  if ($("#answer").dataset.id === id) return;
  const trace = await api(`/api/v1/traces/${id}`);
  if (liveStatus(trace.request) === "running") return;  // follow() shows it
  showAnswer(trace.request.query, trace.response, id);
  if (!trace.response) $("#answer").append(empty("This request was interrupted before it had an answer. ", el("a", { href: `#runs/${id}` }, "See the steps it recorded")));
  $("#answer").scrollIntoView({ block: "start" });
}
export function showAnswer(question, response, id) {
  put("#answer", el("h2", {}, question), response ? answerView(response) : null);
  $("#answer").dataset.id = id;
}
export function clearAnswers() {
  for (const id of ["#answer", "#live", "#story-out", "#eval-out", "#run"]) put(id);
  delete $("#answer").dataset.id;
}

// ---------------------------------------------------------------- agent runs

async function loadRuns(id) {
  waiting("#run-list", "#run");
  const requests = await api("/api/v1/requests"), chosen = id || requests[0]?.id;
  put("#run-list", requests.map((r) => el("li", {}, el("button", { type: "button", "aria-current": r.id === chosen ? "true" : null, onclick: () => { location.hash = `runs/${r.id}`; } }, shortened(r.query, 72), el("span", { className: "meta" }, `${statusWords(liveStatus(r))}, ${when(r.created_at)}`)))));
  if (!chosen) return put("#run", empty("No runs yet. ", el("a", { href: "#research" }, "Ask a question"), ", and its plan, agents and steps appear here."));
  const [trace, memory] = await Promise.all([api(`/api/v1/traces/${chosen}`), api("/api/v1/memory")]);
  put("#run", runView(trace, memory.lessons));
}

// ---------------------------------------------------------------- decisions

function auditTrail(actions) {
  const rows = actions.flatMap((a) => [
    a.reviewer && a.created_at === a.decided_at ? null : { at: a.created_at, what: `Proposed: ${actionName(a)}`, who: "VAIDH", note: a.status === "expired" ? `Closed. ${why(a)}` : "" },
    a.decided_at && a.reviewer ? { at: a.decided_at, what: `${a.status === "rejected" ? "Rejected" : "Approved"}: ${actionName(a)}`, who: personName(a.reviewer), note: a.status === "expired" ? "No longer counts, because the source changed" : a.decision_note || "" } : null,
    a.receipt ? { at: a.receipt.committed_at, what: `Saved once: ${actionName(a)}`, who: "Ledger", note: "Receipt recorded" } : null]).filter((r) => r?.at).reverse().sort((a, b) => new Date(b.at) - new Date(a.at));
  return rows.length ? [el("h2", {}, "Audit trail"), table("Audit trail", [{ label: "When", cell: (r) => when(r.at) }, { label: "What", full: true, cell: (r) => r.what }, { label: "Who", cell: (r) => r.who }, { label: "Note", full: true, cell: (r) => r.note }], rows)] : [];
}

const FLOW = { COMPLETED: "good", FAILED: "bad", BLOCKED: "bad", UNKNOWN: "warn" };
function flowView(w) {
  const stuck = ["RUNNING", "PENDING"].includes(w.status), tried = w.steps.some((s) => s.attempts > 1);
  const out = el("div", { className: "flow" }, el("p", {}, el("b", {}, title(w.workflow_type)), " ", tag(nice(w.status).toLowerCase().replace(/^./, (c) => c.toUpperCase()), FLOW[w.status] || ""), el("span", { className: "meta" }, ` ${when(w.updated_at)}. ${tried ? "A step was retried and recovered from the saved state." : ""}`)),
    el("ol", { className: "track" }, w.steps.map((s) => el("li", { className: s.status }, title(s.name), el("div", { className: "meta" }, `${nice(s.status).toLowerCase()}${s.attempts > 1 ? `, ${s.attempts} attempts` : ""}${s.error ? `: ${s.error}` : ""}`)))));
  if (stuck && me().may_approve) out.append(el("p", {}, el("button", { type: "button", onclick: (e) => busy(e.target, "Checking", async () => { await post(`/api/v1/workflows/${w.id}/resume`); await loadDecisions(); }, out) }, "Resume from the last saved step")));
  return out;
}

async function loadDecisions() {
  waiting("#approvals", "#workflows");
  const [actions, flows] = await Promise.all([api("/api/v1/approvals"), api("/api/v1/workflows")]);
  const reload = async () => { await loadDecisions(); showPending(); };
  const pick = (name) => actions.filter((a) => actionGroup(a) === name).map((a) => actionView(a, reload)), open = pick("waiting"), questions = pick("question"), saved = pick("saved"), closed = pick("closed");
  put("#approvals",
    el("h2", {}, open.length ? `Waiting for a decision (${open.length})` : "Waiting for a decision"), open.length ? open : empty("Nothing is waiting. New proposals appear when a document changes something."),
    questions.length ? [el("h2", {}, "Questions to settle"), questions] : null, saved.length ? [el("h2", {}, "Saved"), saved] : null,
    closed.length ? fold(`${plural(closed.length, "action")} closed without saving`, closed) : null);
  put("#workflows", flows.length ? flows.map(flowView) : empty("No approved action has run yet."));
  put("#audit", auditTrail(actions));
}

// ---------------------------------------------------------------- memory

const STATE = { active: "Current", superseded: "Replaced", stale: "Out of date", unconfirmed: "Unconfirmed" };
const SCOPE = { matter_shared: "Shared with the client", team_internal: "Team only", lawyer_private: "Private to lawyers" };

function factView(key, versions) {
  const now = versions.find((f) => f.status === "active"), others = versions.filter((f) => f !== now), lead = now || others[0], name = factName(key.split(":").slice(key.includes(":") ? 1 : 0).join(":"));
  const value = (f) => (f.status === "unconfirmed" ? el("div", { className: "warn" }, `${dates(f.content)} (unconfirmed, ${source(f.source).toLowerCase()})`) : el("del", {}, `${dates(f.content)} (${STATE[f.status].toLowerCase()}, ${source(f.source).toLowerCase()})`));
  const forget = () => el("button", { type: "button", className: "link", "aria-label": `Forget ${name}`, onclick: async (e) => {
    if (!await confirmed(`Forget "${name}"?`, "Every version of this fact is removed for everyone on the matter. The document stays, but it cannot bring the fact back.", "Forget it")) return;
    e.target.disabled = true;
    try { await api(`/api/v1/memory/${encodeURIComponent(lead.matter)}/${encodeURIComponent(key)}`, { method: "DELETE" }); toast(`Forgotten: ${name}`, "good"); await loadMemory(); } catch (error) { e.target.disabled = false; if (!(error instanceof PersonChanged)) toast(error.message, "bad"); }
  } }, "Forget");
  return el("div", { className: "fact" }, el("div", {}, name),
    el("div", { className: "val" }, now ? el("div", { className: "now" }, dates(now.content)) : null, others.filter((f) => !now || f.content !== now.content || f.status === "unconfirmed").map(value)),
    el("div", { className: "meta from" }, lead.quote ? el("div", {}, quote(lead.quote)) : null, `${title(source(lead.source))}. ${SCOPE[lead.scope] || nice(lead.scope)}. Confidence ${lead.confidence}.`),
    el("div", { className: "act" }, me().may_approve ? forget() : null));
}

export async function loadMemory(part) {
  waiting("#facts", "#lessons");
  const { facts, lessons } = await api("/api/v1/memory"), all = $("#show-old").checked, words = $("#fact-search").value.trim().toLowerCase();
  const groups = {};
  for (const f of facts.filter((x) => (all || x.status === "active") && (!words || `${nice(x.key)} ${factName(x.key.split(":").at(-1))} ${dates(x.content)} ${flat(x.quote)} ${source(x.source)}`.toLowerCase().includes(words)))) {
    const area = f.key.includes(":") ? f.key.split(":")[0] : "matter";
    ((groups[area] ??= {})[f.key] ??= []).push(f);
  }
  const NAME = { matter: "Hearing", commitment: "Who promised what", client_message: "From the client's messages", note: "Private notes" };
  const names = Object.keys(groups).sort((a, b) => (b === "matter") - (a === "matter"));
  put("#facts", names.length ? names.map((n) => el("section", {}, el("h3", {}, NAME[n] || `${title(n)} says`), Object.entries(groups[n]).map(([key, versions]) => factView(key, versions)))) : empty(words ? `No fact matches "${words}".` : "Nothing is remembered yet. Ask a question about the matter first."));
  put("#lessons", lessons.length ? lessons.map((l) => el("div", { className: "lesson" }, el("p", {}, l.content), el("p", { className: "meta" }, `Learned from ${nice(l.detail.failure_mode || "earlier work")}${l.detail.source_request ? " in " : ""}`, l.detail.source_request ? el("span", { className: "id" }, l.detail.source_request) : null, `. Confirmed by the ${l.detail.verified_by}. Confidence ${l.confidence}. ${title(l.status)}.`))) : empty("There are no lessons this person can see. One is recorded when a check finds a mistake worth avoiding."));
  if (part === "lessons" || part === "facts") $(`#${part}-head`).scrollIntoView();
}

// ---------------------------------------------------------------- evaluation

const verdict = (passed) => tag(passed ? "Passed" : "Did not pass", passed ? "good" : "bad");
const cell = (v) => (typeof v === "boolean" ? (v ? "Yes" : "No") : Array.isArray(v) ? v.map(nice).join(", ") || "none" : nice(v));

export function suiteView(result) {
  return [el("h2", {}, "Result ", verdict(result.passed)), el("p", { className: "meta" }, `Finished in ${result.seconds} s with ${plural(result.usage.model_calls, "model call")}${result.usage.degraded_calls ? `. ${plural(result.usage.degraded_calls, "answer")} came from simple rules because the model did not reply` : ""}.`),
    Object.entries(result.parts).map(([name, part]) => el("section", {}, el("h3", {}, `${title(name)} `, verdict(part.passed)), part.note && el("p", { className: "meta" }, part.note), part.metrics.map(metricRow),
      part.rows?.length ? fold(`${plural(part.rows.length, "case")} behind this score`, table(`${title(name)} cases`, Object.keys(part.rows[0]).map((k) => ({ label: title(k), cell: (r) => cell(r[k]) })), part.rows)) : null))];
}

function runScores(r) {
  const m = r.metrics;
  if (m.dev && m.held_out) return `Tuning ${Math.round(m.dev.accuracy * 100)}%, held-out ${Math.round(m.held_out.accuracy * 100)}%`;
  return Object.values(m).flat().map((x) => `${title(x.name)} ${share(x)}`).join("; ");
}

export async function loadEvaluation() {
  waiting("#eval-runs", "#prompts");
  const [runs, prompts] = await Promise.all([api("/api/v1/eval/runs"), api("/api/v1/prompts")]), lead = me().may_approve;
  put("#eval-runs", runs.length ? table("Past evaluation runs", [{ label: "Suite", cell: (r) => title(r.suite_name) }, { label: "Result", cell: (r) => verdict(r.passed) }, { label: "Scores", full: true, cell: runScores }, { label: "When", num: true, cell: (r) => when(r.created_at) }], runs) : empty("No checks have been run in this workspace."));
  const mine = prompts.filter((p) => p.prompt_name === "claim_verifier").sort((a, b) => b.version - a.version), others = prompts.filter((p) => p.prompt_name !== "claim_verifier"), pc = (v) => `${Math.round(v * 100)}%`;
  const version = (p) => el("div", { className: `version ${p.is_active ? "active" : ""}` }, el("p", {}, el("b", {}, `${title(p.prompt_name)}, version ${p.version} `), p.is_active ? tag("In use", "good") : p.metrics.decision === "rejected" ? tag("Rejected", "bad") : tag("Not in use", "")), el("p", {}, p.content),
    p.metrics.why ? [el("p", {}, `Tuning claims ${pc(p.metrics.dev)}, held-out claims ${pc(p.metrics.held_out)}. Wrongly accepted: ${p.metrics.dev_false_accepts ?? 0} tuning, ${p.metrics.held_out_false_accepts ?? 0} held-out.`), el("p", { className: "meta" }, `${title(p.metrics.decision)}: ${p.metrics.why}.`)] : null,
    el("p", { className: "meta" }, `${title(p.origin)}${p.parent_version ? `, written from version ${p.parent_version}` : ""}, ${when(p.created_at)}`));
  put("#prompts", mine.map(version), others.length ? fold(`${plural(others.length, "other instruction")} in use across the agents`, others.map(version)) : null);
  $("#optimize").disabled = !lead;
  $("#optimize-note").textContent = lead ? "" : "Only the lead lawyer can change an instruction.";
  $("#rollback").hidden = !lead || !mine.some((p) => p.is_active && p.parent_version);
}

// ---------------------------------------------------------------- system

let checking = null;
export async function showHealth() {
  const line = $("#health");
  try {
    checking ??= api("/health").finally(() => { checking = null; });  // the masthead and the System page share one check
    const h = await checking, offline = h.models.provider === "mock", down = offline ? [] : Object.values(h.models).filter((m) => m && m.ok === false);
    line.textContent = !h.judgments ? "Judgment library missing" : down.length ? (h.models.provider === "openai" ? "Model not answering" : "Model not answering, rules stand in") : offline ? "Offline rules, no AI model" : "Models ready";
    line.className = `health ${down.length || !h.judgments ? "bad" : offline ? "wait" : ""}`;
    return h;
  } catch (e) {
    if (!(e instanceof PersonChanged)) { line.textContent = "Server not answering"; line.className = "health bad"; }
    throw e;
  }
}

async function loadSystem() {
  waiting("#sys-status");
  put("#sys-people", table("People", [{ label: "Name", cell: (p) => el("b", {}, p.name) }, { label: "Role", cell: (p) => p.role }, { label: "Matter", cell: (p) => p.matters.join(", ") }, { label: "Can read", cell: (p) => p.visibility.map((v) => ({ matter_shared: "shared", team_internal: "team", lawyer_private: "private" }[v])).join(", ") }, { label: "Can approve", cell: (p) => (p.may_approve ? tag("Yes", "good") : "No") }], state.people));
  $("#reset").disabled = me().visibility.length < 2;
  const h = await showHealth(), models = Object.entries(h.models).filter(([, m]) => m?.model), ROLE = { FAST_LOCAL: ["Fast model", "Short answers and sorting"], REASONING: ["Reasoning model", "Research, checking and drafting"] };
  put("#sys-status", ledger([
    ["Service", h.status === "ok" ? tag("Working", "good") : tag("Working with limits", "warn")], ["Workspace database", h.database === "ok" ? tag("Passed its self-check", "good") : tag(h.database, "bad")],
    ["Judgment library", h.judgments ? `${h.judgments} judgments` : tag("Not loaded", "bad"), h.judgments ? null : "Run vaidh ingest, then restart the server."], ["Search encoder", h.query_encoder || "None"],
    h.models.provider === "mock" ? ["Models", tag("Offline rules", "warn"), "VAIDH_LLM_PROVIDER is set to mock, so no AI model is used."] : null,
    ...(h.models.provider === "mock" ? [] : models.map(([tier, m]) => [ROLE[tier]?.[0] || title(tier), m.ok ? tag("Answering", "good") : tag(/limit/.test(m.error || "") ? "Daily limit used up" : "Not answering", "bad"), `${m.model}. ${ROLE[tier]?.[1] || ""}.${m.ok ? "" : h.models.provider === "openai" ? " Questions that need it will fail until it answers." : " Simple rules stand in and are always marked."}`]))]));
}

export const PAGES = { overview: loadOverview, matter: loadMatter, research: loadResearch, runs: loadRuns, decisions: loadDecisions, memory: loadMemory, challenge: loadChallenge, evaluation: loadEvaluation, system: loadSystem };
