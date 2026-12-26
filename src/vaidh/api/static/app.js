import { $, dates, el, factName, nice, plural, seconds, source, title } from "./dom.js";

const STATUS = {
  success: ["Done", "good"], needs_approval: ["Needs approval", "warn"], needs_check: ["The saved state must be checked", "warn"],
  abstained: ["Not enough evidence", "warn"], refused: ["Refused", "bad"], failed: ["Failed", "bad"], running: ["Interrupted", "bad"],
};
const CLAIM = { verified: "Passed the automatic checks. Read the passage before you rely on it.", hedged: "Partly supported. Keep the qualification." };
const STARTERS = {
  A: ["What invoice amount does Aster claim?", "Prepare a brief on the disputed no-dues certificate with useful judgments and missing evidence.", "Did Horizon pay in full?"],
  B: ["What invoice amount does Coastal claim?"],
};

let people = [];
let actor = localStorage.getItem("actor") || "arjun";
let running = 0;
const me = () => people.find((p) => p.id === actor);
const personName = (id) => people.find((p) => p.id === id)?.name || id;
const empty = (text) => el("p", { className: "empty" }, text);

// ---------------------------------------------------------------- server

class PersonChanged extends Error {}

async function api(path, options = {}) {
  const asked = actor;
  const reply = await fetch(path, {
    ...options,
    headers: { "Content-Type": "application/json", "X-Actor": asked },
    body: options.body ? JSON.stringify(options.body) : undefined,
  }).catch(() => { throw new Error("VAIDH did not answer. Check that its window is still open, then try again."); });
  const data = await reply.json().catch(() => ({}));
  if (asked !== actor) throw new PersonChanged();  // one person's records must never appear on another person's screen
  if (!reply.ok) throw new Error(typeof data.detail === "string" ? data.detail : `The server returned ${reply.status}. Check the window where VAIDH is running.`);
  return data;
}
const post = (path, body) => api(path, { method: "POST", body });

/** Runs one action, counts the seconds on its button and shows an error next to it. Nobody can switch person until it ends. */
async function busy(button, label, action, errorPlace) {
  const words = button.textContent, start = Date.now();
  button.disabled = true;
  running += 1;
  $("#actor").disabled = true;
  button.textContent = label;
  const clock = setInterval(() => { button.textContent = `${label}, ${Math.round((Date.now() - start) / 1000)} s`; }, 1000);
  try {
    errorPlace.querySelector(":scope > .problem")?.remove();
    await action();
  } catch (error) {
    if (!(error instanceof PersonChanged)) errorPlace.prepend(el("p", { className: "bad problem", role: "alert" }, error.message));
  } finally {
    clearInterval(clock);
    running -= 1;
    $("#actor").disabled = running > 0;
    button.disabled = false;
    button.textContent = words;
  }
}

// ---------------------------------------------------------------- answers

/** The engine writes numbered headings and dashed points. Show them as headings and lists. */
function prose(text) {
  const box = el("div", { className: "prose" });
  let list = null;
  for (const line of text.split("\n").filter((l) => l.trim())) {
    const heading = line.match(/^\d+\.\s+(.*)/), point = line.match(/^\s*-\s+(.*)/);
    if (point) {
      if (!list) box.append((list = el("ul")));
      list.append(el("li", {}, point[1]));
    } else {
      list = null;
      box.append(heading ? el("h3", {}, heading[1]) : el("p", {}, line));
    }
  }
  return box;
}

function claimView(claim) {
  const sure = claim.status === "verified";
  return el("div", { className: "claim" },
    el("div", { className: "say" }, el("p", {}, claim.text),
      el("p", { className: `meta ${sure ? "good" : "warn"}` }, CLAIM[claim.status] || nice(claim.status)),
      claim.conflict ? el("p", { className: "meta warn" }, "Another finding points the other way.") : null),
    el("div", {}, claim.evidence.map((e) => el("div", { className: "src" },
      el("blockquote", {}, el("mark", { className: "sweep" }, e.quote)),
      el("cite", {}, `${e.title}, ${e.citation || "no citation"}, characters ${e.start} to ${e.end}`)))));
}

function answerView(r) {
  const [label, tone] = STATUS[r.status] || [nice(r.status), ""], use = r.usage, claims = r.claims || [];
  const withheld = r.sections?.legal_research?.withheld || [], memory = r.memory_used || [];
  const text = claims.length ? r.answer.split("\n").filter((l) => !/^\s*-?\s*\[(verified|hedged)\]/.test(l)).join("\n").replace(/^(\d+\. Useful authorities)$/m, "$1\n   - Each one is shown below with its passage.") : r.answer;
  return el("div", { className: "answer" },
    el("p", {}, el("span", { className: `status ${tone}` }, label), ` in ${seconds(r.latency_ms)}, with ${plural(use.model_calls, "model call")} and ${plural(use.tool_calls, "tool call")}.`),
    use.degraded_calls ? el("p", { className: "bad" }, `${plural(use.degraded_calls, "step")} ran on simple rules because the model did not answer.`) : null,
    prose(text),
    claims.length ? [el("h2", {}, "Claims and the words they rest on"), claims.map(claimView)] : null,
    withheld.length ? el("details", {}, el("summary", {}, `${plural(withheld.length, "claim")} held back because the evidence did not support ${withheld.length === 1 ? "it" : "them"}`),
      el("ul", {}, withheld.map((w) => el("li", {}, `${w.text} (${nice(w.status)})`)))) : null,
    memory.length ? el("details", {}, el("summary", {}, `${plural(memory.length, "remembered fact")} used`),
      el("ul", {}, memory.map((m) => el("li", {}, `${nice(m.key)}: ${m.content} (${source(m.source)})`)))) : null);
}

/** Steps that wait for the same earlier work are shown on one line. */
function planLevels(steps) {
  const depth = {};
  const find = (step) => (depth[step.id] ??= step.depends_on.length ? 1 + Math.max(...step.depends_on.map((d) => { const s = steps.find((x) => x.id === d); return s ? find(s) : 0; })) : 0);
  steps.forEach(find);
  const levels = [];
  for (const s of steps) (levels[depth[s.id]] ??= []).push(nice(s.capability));
  return levels.filter(Boolean);
}

async function showTrace(id) {
  const { request, steps } = await api(`/api/v1/traces/${id}`);
  const start = Math.min(...steps.map((s) => s.started_at)), end = Math.max(...steps.map((s) => s.started_at + (s.latency_ms || 0) / 1000));
  const span = Math.max(0.001, end - start), percent = (value) => Math.min(100, (value / span) * 100);
  const plan = JSON.parse(steps.find((s) => s.action === "plan")?.output || '{"steps":[]}');
  $("#trace").replaceChildren(
    el("h2", { style: "margin-top:0" }, "How it ran"),
    el("p", {}, request.route_mode ? `${title(request.complexity.toLowerCase())} request. ${request.route_mode === "PARALLEL" ? "Steps on the same line could run together." : "Steps ran one after another."}` : "One agent chose each step."),
    plan.steps.length ? el("ol", { className: "plan" }, planLevels(plan.steps).map((names) => el("li", {}, names.join(" + ")))) : "",
    el("details", {}, el("summary", {}, `All ${plural(steps.length, "recorded step")}`),
      el("ul", { className: "steps" }, steps.map((s) => el("li", { className: s.status },
        el("details", {}, el("summary", {}, el("span", {}, nice(s.action)), el("span", { className: "meta" }, s.status === "ok" ? seconds(s.latency_ms) : nice(s.status))),
          el("pre", {}, [JSON.stringify(s.input, null, 1), s.output, s.error].filter(Boolean).join("\n\n"))),
        el("div", { className: "lane" }, el("i", { style: `left:${percent(s.started_at - start)}%;width:${percent((s.latency_ms || 0) / 1000)}%` })))))));
}

// ---------------------------------------------------------------- ask

const PARTYLESS = ["commitment", "hearing", "client_message", "note"];
const OLD = ["superseded", "stale"];

/** Puts what each side says next to each other. Everything shown comes from stored facts. */
function accountsView(facts) {
  const sided = facts.map((f) => ({ ...f, party: f.key.split(":")[0], topic: f.key.split(":").slice(1).join(":") })).filter((f) => f.topic && !PARTYLESS.includes(f.party));
  const parties = [...new Set(sided.map((f) => f.party))];
  if (!parties.length) return [el("h2", {}, "The two accounts"), empty("Nothing has been read yet. Ask the first question, and what each side says appears here.")];
  const topics = [...new Set(sided.filter((f) => !f.topic.startsWith("evidence_gap")).map((f) => f.topic))];
  const now = (party, topic) => sided.find((f) => f.party === party && f.topic === topic && f.status === "active");
  const before = (party, topic) => sided.find((f) => f.party === party && f.topic === topic && OLD.includes(f.status) && f.content !== now(party, topic)?.content);
  const state = (topic) => { const said = parties.map((p) => now(p, topic)?.content); return said.some((x) => !x) ? 1 : new Set(said).size > 1 ? 0 : 2; };
  topics.sort((a, b) => state(a) - state(b));
  const gaps = sided.filter((f) => f.topic.startsWith("evidence_gap") && f.status === "active");
  return [
    el("h2", {}, parties.length > 1 ? "The two accounts" : `What ${title(parties[0])} says`),
    el("table", { className: "accounts" },
      el("thead", {}, el("tr", {}, el("td", {}), parties.map((p) => el("th", { scope: "col" }, `${title(p)} says`)))),
      el("tbody", {}, topics.map((t) => el("tr", { className: state(t) === 2 ? "same" : "" }, el("th", { scope: "row" }, factName(t)),
        parties.map((p) => { const f = now(p, t), old = before(p, t); return el("td", {}, old ? el("del", {}, dates(old.content)) : null, f ? dates(f.content.replace(/^says /, "")) : el("span", { className: "meta" }, "Does not say")); }))))),
    el("p", { className: "meta" }, "These are the parties' statements, not findings by a court. Points they dispute come first."),
    gaps.length ? [el("h2", {}, "Still missing"), el("ul", { className: "plain missing" }, gaps.map((g) => el("li", {}, g.content, el("span", { className: "meta" }, ` ${source(g.source)}`))))] : null,
  ].flat(Infinity).filter(Boolean);
}

async function loadAsk() {
  const [requests, memory] = await Promise.all([api("/api/v1/requests"), api("/api/v1/memory")]);
  $("#board").replaceChildren(...accountsView(memory.facts));
  $("#starters").replaceChildren(...(STARTERS[me().matters[0]] || []).map((q) => el("button", { type: "button", onclick: () => { $("#q").value = q; $("#q").focus(); } }, q)));
  $("#history").replaceChildren(...(requests.length ? requests.slice(0, 8).map((r) => el("li", {},
    el("button", { onclick: (e) => busy(e.target, "Opening", () => openRequest(r.id), $("#answer")) }, r.query.length > 90 ? `${r.query.slice(0, 88)}…` : r.query),
    el("div", { className: "meta" }, `${(STATUS[r.status] || [nice(r.status)])[0]}, ${seconds(r.latency_ms)}`))) : [el("li", { className: "empty" }, "No questions yet.")]));
}

async function openRequest(id) {
  const trace = await api(`/api/v1/traces/${id}`);
  $("#answer").replaceChildren(...(trace.response ? [el("h2", {}, trace.request.query), answerView(trace.response)] : [empty("This request was interrupted before it had an answer.")]));
  await showTrace(id);
  $("#answer").scrollIntoView({ block: "start" });
}

$("#q").addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); $("#ask-form").requestSubmit(); } });
$("#ask-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const question = $("#q").value.trim();
  if (!question) return $("#q").focus();
  busy($("#ask-btn"), "Working", async () => {
    const r = await post("/api/v1/query", { query: question, orchestration: $("#mode").value });
    $("#answer").replaceChildren(el("h2", {}, question), answerView(r));
    await showTrace(r.request_id);
    await loadAsk();
    showPending();
  }, $("#answer"));
});

// ---------------------------------------------------------------- matter file

const eventKind = (type) => (type === "add_documents" ? "doc" : /fault|restart/.test(type) ? "fault" : "done");

function showStory(story) {
  const last = story.past.at(-1);
  $("#story-pos").textContent = last ? `Event ${story.cursor} of ${story.total}. The matter is now at ${dates(last.at)}.` : `Nothing has happened yet. ${story.total} events are waiting.`;
  $("#events").replaceChildren(...Array.from({ length: story.total }, (_, i) => {
    const e = story.past[i], words = e && `${e.event_id}: ${e.type === "add_documents" ? e.documents.map(source).join("; ") : e.request_id ? `request ${e.request_id}` : nice(e.type)}`;
    return e ? el("li", { className: eventKind(e.type), title: words }, el("span", { className: "sr" }, words)) : el("li", { "aria-hidden": "true" });
  }));
  $("#next").disabled = story.cursor >= story.total;
}

/** A value that differs between two versions of its source, with the exact words of both. */
function changesView(facts) {
  const pairs = facts.filter((f) => f.status === "active").map((now) => [facts.find((f) => f.key === now.key && OLD.includes(f.status) && f.content !== now.content), now]).filter(([old]) => old);
  if (!pairs.length) return [];
  const side = (f, cls) => el("div", { className: cls }, el("p", { className: "value" }, dates(f.content)), f.quote ? el("p", {}, el("mark", {}, f.quote.replace(/\s+/g, " "))) : null, el("p", { className: "meta" }, source(f.source)));
  return [el("h2", {}, "What changed"), ...pairs.map(([old, now]) => el("div", { className: "change" }, el("h3", {}, nice(factName(now.key.split(":").at(-1))) + (now.key.includes(":") ? ` (${title(now.key.split(":")[0])})` : "")), side(old, "before"), side(now, "after")))];
}

/** The text keeps the line breaks and joined letters of its PDF. A long line continues, unless the next one starts a numbered paragraph. */
function reflow(text) {
  const lines = text.replaceAll("\ufb01", "fi").replaceAll("\ufb02", "fl").split("\n");
  return lines.map((line, i) => (i === lines.length - 1 ? line : line + (line.length > 60 && !/^([A-Z]{1,2}\d+\.|\[|[A-Z][a-z]+:)/.test(lines[i + 1]) ? " " : "\n"))).join("");
}

/** Marks the words that stored facts were taken from. */
function highlighted(text, quotes) {
  const spans = [];
  for (const q of new Set(quotes)) {
    const words = q.trim().split(/\s+/).map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
    const hit = text.match(new RegExp(words.join("\\s+")));
    if (hit) spans.push([hit.index, hit.index + hit[0].length]);
  }
  const out = [];
  let at = 0;
  for (const [from, to] of spans.sort((a, b) => a[0] - b[0])) {
    if (to <= at) continue;
    out.push(text.slice(at, Math.max(at, from)), el("mark", {}, text.slice(Math.max(at, from), to)));
    at = to;
  }
  return [...out, text.slice(at)];
}

function showDocument(doc, facts, button) {
  for (const b of document.querySelectorAll("#docs button")) b.toggleAttribute("aria-current", b === button);
  const quotes = facts.filter((f) => f.source === `${doc.doc_id}:${doc.version}` && f.quote).map((f) => f.quote);
  $("#doc").replaceChildren(
    el("h3", {}, source(`${doc.doc_id}:${doc.version}`)),
    el("p", { className: "meta" }, `${title(doc.kind)}, received ${dates(doc.delivered_at)}. ${quotes.length ? "Highlighted words are where stored facts came from." : "No stored fact comes from this document yet."}`),
    el("div", { className: "text" }, highlighted(reflow(doc.text), quotes)));
}

async function loadFile() {
  const [story, matter, memory] = await Promise.all([api("/api/v1/story"), api(`/api/v1/matters/${me().matters[0]}`), api("/api/v1/memory")]);
  showStory(story);
  $("#matter-title").textContent = matter.matter.title;
  $("#changes").replaceChildren(...changesView(memory.facts));

  const docs = matter.documents;
  $("#docs").replaceChildren(...docs.map((d) => {
    const b = el("button", {}, source(d.doc_id), el("span", { className: "meta" }, `Version ${d.version.slice(1)}`));
    b.onclick = () => { showDocument(d, memory.facts, b); if (innerWidth <= 800) { $("#doc").focus({ preventScroll: true }); $("#doc").scrollIntoView(); } };
    return el("li", {}, b);
  }));
  const first = docs.findIndex((d) => d.supersedes);
  if (docs.length) showDocument(docs[Math.max(0, first)], memory.facts, $("#docs").children[Math.max(0, first)].firstChild);
  else $("#doc").replaceChildren(empty("This person cannot open any document in this matter."));

  const fill = (id, rows, view, none) => $(id).replaceChildren(...(rows.length ? rows.map((r) => el("li", {}, view(r))) : [el("li", { className: "empty" }, none)]));
  fill("#alerts", matter.alerts, alertView, "No alerts. New documents are reviewed as you play the events.");
  fill("#calendar", matter.calendar, (c) => [el("div", {}, c.title), el("div", { className: "meta" }, `${dates(c.at)}${c.owner ? `, ${personName(c.owner)}` : ""}`)], "Nothing scheduled.");
  fill("#tasks", matter.tasks, (t) => [el("div", {}, title(t.title)), el("div", { className: "meta" }, [t.owner && personName(t.owner), t.due && `due ${dates(t.due)}`].filter(Boolean).join(", "))], "No tasks.");
}
/** "matter-a-response v2: horizon:payment_date is 2026-03-30; ..." becomes a heading and at most three points. */
function alertView(a) {
  const [, id, version, rest] = a.summary.match(/^(\S+) v(\d+): ([\s\S]*)$/) || [null, "", "", a.summary];
  const points = rest.split(/;\s+(?=[a-z_]+(?::| is | changed ))/).map((p) => title(dates(p).replace(/^\w+:evidence_gap:\d+ is /, "Still missing: ").replace(/^client_message:|^commitment:/, "").replace(/ is says /, ": ").replace(/^(\w+):(\w+)/, (_, who, what) => `${title(who)} ${nice(what)}`)));
  return [el("div", { className: a.severity === "high" ? "status" : "" }, id ? `${source(id)}, version ${version}` : "Alert"),
    points.slice(0, 3).map((p) => el("div", {}, p)), points.length > 3 ? el("div", { className: "meta" }, `and ${points.length - 3} more`) : null,
    el("div", { className: "meta" }, a.recommended_action ? `Proposed: ${a.recommended_action.split(", ").map(nice).join(", ")}` : "No action needed")];
}

const storyAnswer = (x) => el("div", { className: "result" }, el("p", { className: "meta" }, `${personName(x.actor)} asked`), el("h2", { style: "margin-top:0" }, x.request), answerView(x.response));

function storyResult(r) {
  const out = [];
  if (r.hidden) out.push(el("p", { className: "result" }, `This event was handled for ${r.asked_by}, who may read things that ${me().name} may not. `
    + (r.type === "deliver_request" ? `To read the answer, choose ${r.asked_by} under Working as, then look in the earlier questions on the Ask page.` : `To see the outcome, choose ${r.readers.join(" or ")} under Working as.`)));
  if (r.note) out.push(el("p", { className: "result" }, r.note));
  if (r.response) out.push(storyAnswer(r));
  if (r.during_write) out.push(el("p", { className: "warn status" }, `Event ${r.during_write} happened while that action was being saved.`));
  if (r.review) {
    const found = r.review.proposals;
    out.push(el("div", { className: "result" }, el("p", { className: "status" }, found.length ? `New documents arrived. The review proposed ${plural(found.length, "action")}:` : "New documents were recorded. No action was proposed."),
      found.length ? el("ul", {}, found.map((p) => el("li", {}, `${title(p.intent)} (${nice(p.status)})`))) : null));
  }
  if (r.then) out.push(storyAnswer(r.then));
  return out;
}
$("#next").onclick = async () => {
  await busy($("#next"), "Playing", async () => {
    const story = await post(`/api/v1/story/next?policy=${$("#policy").value}`);
    $("#story-out").replaceChildren(...storyResult(story.result || {}));
  }, $("#story-out"));
  await loadFile();  // after busy, so the last event leaves the button switched off
  showPending();
};
$("#reset").onclick = () => {
  if (!confirm("Start the story over? This clears the requests, memory and saved actions in this workspace.")) return;
  busy($("#reset"), "Clearing", async () => {
    await post("/api/v1/story/reset");
    clearAnswers();
    await loadFile();
    showPending();
  }, $("#story-out"));
};

// ---------------------------------------------------------------- decisions

async function showPending() {
  const waiting = await api("/api/v1/approvals").then((rows) => rows.filter((a) => a.status === "pending").length).catch((e) => (e instanceof PersonChanged ? null : 0));
  if (waiting === null) return;  // the new person's own count is on its way
  $("#pending").textContent = waiting;
  $("#pending").hidden = !waiting;
}

const HIDE = ["matter", "source", "changed", "artifact"];  // the page and the line under the action already say these
const FIELD = { operation: "What it does", visibility: "Who can see it", remind_at: "Remind at", hearing_at: "Hearing", location: "Place", body: "Message" };

function actionView(a) {
  const [kind, subject] = a.intent.split(":"), group = actionGroup(a);
  const closed = group === "closed", fields = Object.entries(a.payload).filter(([k, v]) => v !== null && typeof v !== "object" && !HIDE.includes(k));
  const card = el("article", { className: `slip ${closed ? "closed" : ""}` }, el("h3", {}, title(kind) + (subject ? `: ${nice(subject)}` : "")));
  if (group === "waiting" && me().may_approve) {
    const decide = (label, approve) => el("button", { className: approve ? "primary" : "", onclick: (e) => busy(e.target, "Saving", async () => { await post(`/api/v1/approvals/${a.id}/decide`, { approve }); await loadDecisions(); showPending(); }, card) }, label);
    card.append(el("div", { className: "row" }, decide("Approve", true), decide("Reject", false)));
  } else card.append(el("p", { className: `meta status ${group === "saved" ? "good" : group === "waiting" || group === "question" ? "warn" : ""}` }, { waiting: "Waiting for the lead lawyer", question: "Needs an answer from a person", saved: "Saved once", closed: title(a.action_status) }[group]));
  if (!closed) card.append(el("dl", {}, fields.map(([k, v]) => [el("dt", {}, FIELD[k] || title(k)), el("dd", {}, k === "owner" ? personName(v) : k === "operation" || k === "visibility" ? title(v) : dates(v))])));
  const based = a.sources.map((s) => source(`${s.document_id}:${s.version}`)).join("; ");
  const why = a.reason && !["committed"].includes(a.reason) ? `${title(a.reason.replace(/matter-\w-[\w-]+/, (id) => source(id).toLowerCase()).replace(/\bv(\d+)\b/, "version $1"))}. ` : "";
  card.append(el("p", { className: "meta foot" }, `${why}${based ? `Based on ${based}.` : "Not based on a document."}${a.receipt ? ` Receipt recorded ${dates(a.receipt.committed_at)} UTC.` : ""}`));
  return card;
}
const actionGroup = (a) => (a.receipt ? "saved" : a.status === "pending" ? "waiting" : a.action_status === "needs_clarification" ? "question" : "closed");

async function loadDecisions() {
  const [actions, flows] = await Promise.all([api("/api/v1/approvals"), api("/api/v1/workflows")]);
  const pick = (name) => actions.filter((a) => actionGroup(a) === name).map(actionView);
  const waiting = pick("waiting"), questions = pick("question"), saved = pick("saved"), closed = pick("closed");
  $("#approvals").replaceChildren(...[
    el("h2", {}, waiting.length ? `Waiting for a decision (${waiting.length})` : "Waiting for a decision"), waiting.length ? waiting : empty("Nothing is waiting."),
    questions.length ? [el("h2", {}, "Questions to settle"), questions] : null,
    saved.length ? [el("h2", {}, "Saved"), saved] : null,
    closed.length ? el("details", {}, el("summary", {}, `${plural(closed.length, "action")} closed without saving`), closed) : null,
  ].flat(Infinity).filter(Boolean));
  $("#workflows").replaceChildren(...(flows.length ? flows.map((w) => el("div", { className: "flow" },
    el("p", {}, el("span", { className: "status" }, title(w.workflow_type)), `, ${nice(w.status).toLowerCase()}`),
    el("ol", { className: "run" }, w.steps.map((s) => el("li", { className: s.status }, title(s.name), el("div", { className: "meta" }, `${nice(s.status).toLowerCase()}${s.attempts > 1 ? `, ${s.attempts} attempts` : ""}${s.error ? `: ${s.error}` : ""}`)))),
    ["RUNNING", "PENDING"].includes(w.status) && me().may_approve ? el("p", {}, el("button", { onclick: (e) => busy(e.target, "Checking", async () => { await post(`/api/v1/workflows/${w.id}/resume`); await loadDecisions(); }, $("#workflows")) }, "Resume from the last saved step")) : null)) : [empty("No approved action has run yet.")]));
}

// ---------------------------------------------------------------- memory

const STATE = { active: "Current", superseded: "Replaced", stale: "Out of date", unconfirmed: "Unconfirmed" };

function factView(key, versions) {
  const now = versions.find((f) => f.status === "active"), others = versions.filter((f) => f !== now), lead = now || others[0];
  const value = (f) => (f.status === "unconfirmed" ? el("div", { className: "warn" }, `${dates(f.content)} (unconfirmed, ${source(f.source).toLowerCase()})`) : el("del", {}, `${dates(f.content)} (${STATE[f.status].toLowerCase()}, ${source(f.source).toLowerCase()})`));
  return el("div", { className: "fact" }, el("div", {}, factName(key.split(":").slice(key.includes(":") ? 1 : 0).join(":"))),
    el("div", {}, now ? el("div", { className: "now" }, dates(now.content)) : null, others.filter((f) => !now || f.content !== now.content || f.status === "unconfirmed").map(value)),
    el("div", { className: "meta" }, lead.quote ? el("mark", {}, lead.quote.replace(/\s+/g, " ")) : null, ` ${title(source(lead.source))}`));
}

async function loadMemory() {
  const { facts, lessons } = await api("/api/v1/memory"), all = $("#show-old").checked;
  const groups = {};
  for (const f of facts.filter((x) => all || x.status === "active")) {
    const area = f.key.includes(":") ? f.key.split(":")[0] : "matter";
    ((groups[area] ??= {})[f.key] ??= []).push(f);
  }
  const NAME = { matter: "Hearing", commitment: "Who promised what", client_message: "From the client's messages", note: "Private notes" }, FIRST = ["matter"];
  const names = Object.keys(groups).sort((a, b) => FIRST.includes(b) - FIRST.includes(a));
  $("#facts").replaceChildren(...(names.length ? names.map((n) => el("div", {}, el("h2", {}, NAME[n] || `${title(n)} says`), Object.entries(groups[n]).map(([key, versions]) => factView(key, versions)))) : [empty("Nothing is remembered yet. Ask a question about the matter first.")]));
  $("#lessons").replaceChildren(...(lessons.length ? lessons.map((l) => el("div", { className: "lesson" }, el("p", {}, l.content), el("p", { className: "meta" }, `Confirmed by the ${l.detail.verified_by}. Confidence ${l.confidence}.`))) : [empty("There are no lessons this person can see.")]));
}
$("#show-old").onchange = loadMemory;

// ---------------------------------------------------------------- quality

const share = (m) => (m.value == null ? "Not measured" : m.denominator ? `${m.numerator} of ${m.denominator}` : m.value <= 1 ? `${Math.round(m.value * 100)}%` : String(m.value));
const verdict = (passed) => el("span", { className: `status ${passed ? "good" : "bad"}` }, passed ? "passed" : "did not pass");

async function loadQuality() {
  const [runs, prompts] = await Promise.all([api("/api/v1/eval/runs"), api("/api/v1/prompts")]);
  $("#runs").replaceChildren(...(runs.length ? runs.map((r) => el("li", {}, `${title(r.suite_name)} `, verdict(r.passed), el("span", { className: "meta" }, `, ${dates(r.created_at)} UTC`))) : [el("li", { className: "empty" }, "No checks have been run in this workspace.")]));
  $("#prompts").replaceChildren(...prompts.filter((p) => p.version > 1 || p.prompt_name === "claim_verifier").map((p) => el("div", { className: "version" },
    el("p", {}, el("span", { className: "status" }, `${title(p.prompt_name)}, version ${p.version}`), p.is_active ? el("span", { className: "good" }, ", in use") : ", not in use"), el("p", {}, p.content),
    p.metrics.why ? el("p", { className: "meta" }, `${title(p.metrics.decision)}: ${p.metrics.why}. Tuning claims ${Math.round(p.metrics.dev * 100)}%, held-out claims ${Math.round(p.metrics.held_out * 100)}%.`) : null)));
}
const runSuite = (suite, button) => busy(button, "Running", async () => {
  const result = await post("/api/v1/eval/run", { suite });
  $("#eval-out").replaceChildren(...Object.entries(result.parts).map(([name, part]) => el("div", {}, el("h2", {}, `${title(name)} `, verdict(part.passed)),
    part.metrics.map((m) => el("div", { className: "metric" }, el("span", {}, title(m.name)), el("div", { className: "lane" }, m.value != null && m.value <= 1 ? el("i", { style: `left:0;min-width:0;width:${m.value * 100}%` }) : null), el("b", {}, share(m)))))));
  await loadQuality();
}, $("#eval-out"));
$("#run-smoke").onclick = (e) => runSuite("smoke", e.target);
$("#run-verifier").onclick = (e) => runSuite("verifier", e.target);
$("#optimize").onclick = (e) => busy(e.target, "Testing", async () => { await post("/api/v1/prompts/optimize", { rounds: 1 }); await loadQuality(); }, $("#prompts"));

// ---------------------------------------------------------------- start

const PAGES = { ask: loadAsk, file: loadFile, decide: loadDecisions, memory: loadMemory, quality: loadQuality };

function open(tab) {
  for (const b of document.querySelectorAll("nav [data-tab]")) b.dataset.tab === tab ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current");
  for (const p of document.querySelectorAll(".panel")) p.hidden = p.id !== tab;
  history.replaceState(null, "", `#${tab}`);
  const page = $(`#${tab}`);
  page.querySelector(":scope > .problem")?.remove();
  PAGES[tab]().catch((e) => { if (!(e instanceof PersonChanged)) page.prepend(el("p", { className: "bad problem", role: "alert" }, e.message)); });
}
const current = () => (PAGES[location.hash.slice(1)] ? location.hash.slice(1) : "ask");
document.querySelectorAll("nav [data-tab]").forEach((b) => { b.onclick = () => { open(b.dataset.tab); scrollTo(0, 0); }; });
addEventListener("hashchange", () => { if (PAGES[location.hash.slice(1)]) open(current()); });

function clearAnswers() { for (const id of ["#answer", "#trace", "#story-out"]) $(id).replaceChildren(); }

async function describePerson() {
  const p = me(), sees = p.visibility.includes("lawyer_private") ? "all records" : p.visibility.includes("team_internal") ? "shared and internal records" : "shared records only";
  $("#who-note").textContent = `${p.role}. Can read ${sees}${p.may_approve ? " and approve actions" : ""}.`;
  const matters = await api("/api/v1/matters");
  $("#matter-title").textContent = matters[0]?.title || "";
}

async function showHealth() {
  const h = await api("/health"), offline = h.models.provider === "mock";
  const down = offline ? [] : Object.values(h.models).filter((m) => m && m.ok === false);
  $("#health").textContent = !h.judgments ? "There is no judgment library. Run vaidh ingest, then restart." : down.length ? `${h.judgments} judgments. The model server is not answering, so simple rules stand in.` : `${h.judgments} judgments. ${offline ? "Offline rules only, no AI model." : "AI models are ready."}`;
  $("#health").className = down.length || !h.judgments ? "bad" : "";
}

people = await api("/api/v1/actors");
if (!me()) actor = people[0].id;
$("#actor").replaceChildren(...people.map((p) => el("option", { value: p.id, selected: p.id === actor }, p.name)));
$("#actor").onchange = (e) => {
  actor = e.target.value;
  localStorage.setItem("actor", actor);
  clearAnswers();
  describePerson().catch(() => {});  // a newer choice replaces this one
  showPending();
  open(current());
};
describePerson();
showPending();
open(current());
showHealth();
