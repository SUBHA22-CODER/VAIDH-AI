const $ = (s) => document.querySelector(s);
// text only: nothing from a document is ever parsed as HTML
const el = (tag, props = {}, ...kids) => {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) k in n ? (n[k] = v) : n.setAttribute(k, v);
  n.append(...kids.flat().filter((x) => x != null && x !== false));
  return n;
};
const STATUS = { success: ["Done", "good"], needs_approval: ["Needs approval", "warn"], needs_check: ["Check what was saved", "warn"], abstained: ["Not enough evidence", "warn"], refused: ["Refused", "bad"], failed: ["Failed", "bad"], running: ["Interrupted", "bad"] };
const CLAIM = { verified: "The passage supports this", hedged: "Partly supported, keep the qualification" };
const STANCE = { supports: "Supports the proposition", opposes: "Goes against the proposition", qualifies: "Limits the proposition" };
let actor = localStorage.getItem("actor") || "arjun", people = [];
const me = () => people.find((p) => p.id === actor);

// -- server ------------------------------------------------------------------
class PersonChanged extends Error {}
async function api(path, opt = {}) {
  const asked = actor;
  let r;
  try {
    r = await fetch(path, { ...opt, headers: { "Content-Type": "application/json", "X-Actor": asked }, body: opt.body ? JSON.stringify(opt.body) : undefined });
  } catch {
    throw new Error("VAIDH is not answering. Check that `vaidh serve` is still running.");
  }
  const j = await r.json().catch(() => ({}));
  if (asked !== actor) throw new PersonChanged(); // one person's records must never appear on another person's screen
  if (!r.ok) throw new Error(typeof j.detail === "string" ? j.detail : `The server returned ${r.status}. Check the terminal where VAIDH is running.`);
  return j;
}
const post = (path, body) => api(path, { method: "POST", body });
const problem = (e, out) => { if (!(e instanceof PersonChanged)) out.replaceChildren(el("p", { className: "error", role: "alert" }, e.message)); };
async function busy(btn, label, fn, out) {
  const old = btn.textContent, t = Date.now();
  btn.disabled = true;
  const tick = setInterval(() => (btn.textContent = `${label} ${Math.round((Date.now() - t) / 1000)}s`), 500);
  try { await fn(); } catch (e) { problem(e, out); } finally { clearInterval(tick); btn.disabled = false; btn.textContent = old; }
}

// -- words -------------------------------------------------------------------
const nice = (t) => String(t ?? "").replaceAll("_", " ").replace(/:(?=\S)/g, ": ");
const cap = (t) => { t = String(t ?? ""); return t.charAt(0).toUpperCase() + t.slice(1); };
const docName = (t) => cap(String(t).replace(/^matter-\w-/, "").replaceAll("-", " ").replace(/:(?=v\d)/, " "));
const alertText = (t) => cap(String(t).replace(/^matter-\w-(\S+)/, (_, d) => d.replaceAll("-", " ")).replaceAll("commitment:", "").replace(/\b(aster|horizon):/g, (_, p) => `${cap(p)} `).replace(/client_message:/g, "").replace(/evidence_gap:\d+ is /g, "gap: ").replaceAll("_", " ").replaceAll(" is says ", " now says ").replace(/\d{4}-\d\d-\d\d/g, when));
const secs = (ms) => (ms >= 1000 ? `${(ms / 1000).toFixed(1)}s` : `${Math.round(ms || 0)}ms`);
const count = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
const MONTHS = "January February March April May June July August September October November December".split(" ");
function when(t) { // read from the text itself, so the time shown is the time recorded, whatever the computer's time zone
  const m = /^(\d{4})-(\d\d)-(\d\d)(?:T(\d\d:\d\d)\S*?(\+05:30|\+00:00|Z)?$)?/.exec(t ?? "");
  if (!m) return String(t ?? "");
  const zone = { "+05:30": " IST", "+00:00": " UTC", Z: " UTC" }[m[5]] || "";
  return `${+m[3]} ${MONTHS[m[2] - 1]} ${m[1]}${m[4] ? `, ${m[4]}${zone}` : ""}`;
}
const empty = (t, tag = "p") => el(tag, { className: "empty" }, t);

// -- answers -----------------------------------------------------------------
function accountsTable(rows) {
  const parties = [...new Set(rows.flatMap((r) => r.says.map((s) => s.party)))];
  return el("div", { className: "accounts scroll" }, el("table", {},
    el("thead", {}, el("tr", {}, el("th", { scope: "col" }, "Point"), parties.map((p) => el("th", { scope: "col" }, p)))),
    el("tbody", {}, rows.map((r) => el("tr", { className: r.state === "contested" ? "contested" : "" },
      el("th", { scope: "row" }, r.point, el("small", {}, cap(r.state))),
      parties.map((p) => { const s = r.says.find((x) => x.party === p); return el("td", {}, s ? when(s.value) : el("span", { className: "meta" }, "Not stated"), s?.source && el("small", {}, docName(s.source))); }))))));
}
function readAccount(line) {
  const m = /^\s*- (.+?) \[(agreed|contested|one side only)\]: (.+)$/.exec(line);
  if (!m) return null;
  const says = m[3].split(/; (?=[A-Z][\w &.]*: )/).map((x) => /^([^:]+): (.+?)(?: \((\S+ v\d+)\))?$/.exec(x));
  return says.every(Boolean) ? { point: m[1], state: m[2], says: says.map((s) => ({ party: s[1], value: s[2], source: s[3] })) } : null;
}
function answerBody(text) { // the answer is plain text with a few fixed shapes; anything unknown stays a paragraph
  const out = [], lines = text.split("\n").filter((l) => l.trim());
  let rows = null, list = null;
  lines.forEach((l, i) => {
    const a = readAccount(l);
    if (a) { if (!rows) out.push((rows = [])); rows.push(a); list = null; return; }
    rows = null;
    if (/^\s*- /.test(l)) { if (!list) out.push((list = el("ul"))); list.append(el("li", {}, l.replace(/^\s*- /, ""))); return; }
    list = null;
    const heads = /^\s*- /.test(lines[i + 1] || "") && l.length < 90 && /^\d+\. |:$/.test(l);
    out.push(el(heads ? "h3" : "p", { className: /^(Stopped because|Draft research)/.test(l) ? "meta" : "" }, l));
  });
  return el("div", { className: "sheet body" }, out.map((x) => (Array.isArray(x) ? accountsTable(x) : x)));
}
function claimView(c) {
  const ok = c.status === "verified";
  return el("div", { className: `claim ${ok ? "" : "weak"}` },
    el("div", { className: "say" }, el("p", {}, c.text),
      el("p", { className: `meta ${ok ? "good" : "warn"}` }, `${CLAIM[c.status] || cap(nice(c.status))}. Confidence ${c.confidence}.`),
      STANCE[c.stance] && el("p", { className: "meta" }, `${STANCE[c.stance]}.`),
      c.conflict && el("p", { className: "meta warn" }, "Another finding pulls the other way.")),
    el("div", { className: "tie" }),
    el("div", {}, c.evidence.map((e) => el("div", { className: "src" }, el("blockquote", {}, e.quote), el("cite", {}, `${e.title}, ${e.citation || "no citation"}, characters ${e.start} to ${e.end}`)))));
}
function answerView(r) {
  const [label, cls] = STATUS[r.status] || [cap(nice(r.status)), ""], u = r.usage, claims = r.claims || [];
  const withheld = r.sections?.legal_research?.withheld || [];
  const text = claims.length ? r.answer.split("\n").filter((l) => !/^\[(verified|hedged)/.test(l)).join("\n") : r.answer;
  return [
    el("div", { className: "outcome" }, el("span", { className: `status ${cls}` }, label),
      el("span", { className: "meta" }, `${secs(r.latency_ms)}, ${count(u.model_calls, "model call")}, ${count(u.tool_calls, "tool call")}, ${count(u.input_tokens + u.output_tokens, "token")}`),
      u.degraded_calls ? el("span", { className: "meta bad" }, `${count(u.degraded_calls, "step")} ran without a model`) : null),
    text.trim() ? answerBody(text) : null,
    claims.length ? el("div", { className: "claims" }, el("h2", {}, "Claims and their sources"), claims.map(claimView)) : null,
    withheld.length ? el("details", { className: "more" }, el("summary", {}, `${count(withheld.length, "claim")} held back because the evidence did not support ${withheld.length === 1 ? "it" : "them"}`), el("ul", { className: "held" }, withheld.map((w) => el("li", {}, el("p", {}, w.text), el("p", { className: "meta" }, cap(nice(w.status))))))) : null,
    r.memory_used?.length ? el("details", { className: "more" }, el("summary", {}, `${count(r.memory_used.length, "remembered fact")} used`), el("ul", {}, r.memory_used.map((m) => el("li", {}, `${cap(nice(m.key))}: ${m.content} `, el("span", { className: "meta" }, docName(m.source)))))) : null,
  ].filter(Boolean);
}

// -- how it ran --------------------------------------------------------------
async function showTrace(id) {
  const t = await api(`/api/v1/traces/${id}`), S = t.steps;
  if (!S.length) return $("#trace").replaceChildren(empty("No steps were recorded."));
  const t0 = Math.min(...S.map((s) => s.started_at)), end = Math.max(...S.map((s) => s.started_at + (s.latency_ms || 0) / 1000)), span = Math.max(0.001, end - t0);
  const lane = (s) => { const left = Math.min(98, ((s.started_at - t0) / span) * 100); return el("div", { className: "lane" }, el("i", { style: `left:${left}%;width:${Math.min(100 - left, ((s.latency_ms || 0) / 1000 / span) * 100)}%` })); };
  const failed = (s) => (["error", "blocked"].includes(s.status) ? "error-step" : "");
  const plan = JSON.parse(S.find((s) => s.action === "plan")?.output || '{"steps":[]}').steps || [];
  const main = S.filter((s) => s.action.startsWith("step:"));
  const after = (s) => plan.find((p) => p.capability === s.action.slice(5))?.depends_on || [];
  $("#trace").replaceChildren(...[
    el("p", { className: "meta" }, t.request.route_mode ? `${cap(nice(t.request.complexity).toLowerCase())} request, ${nice(t.request.route_mode).toLowerCase()} steps, ${nice(t.request.model_tier).toLowerCase()} model.` : "One agent chose each step."),
    main.length ? el("ol", { className: "plan" }, main.map((s) => el("li", { className: failed(s) }, el("div", { className: "row" }, el("span", {}, cap(nice(s.action.slice(5)))), el("span", { className: "meta" }, s.status === "ok" ? secs(s.latency_ms) : nice(s.status))), lane(s), after(s).length ? el("div", { className: "meta" }, `After ${after(s).map(nice).join(", ")}`) : null))) : null,
    el("details", { className: "more" }, el("summary", {}, `All ${count(S.length, "recorded step")}`),
      el("ul", { className: "steps" }, S.map((s) => el("li", { className: failed(s) }, el("details", {}, el("summary", {}, el("span", {}, `${cap(nice(s.agent_name))}: ${nice(s.action)}`), el("span", { className: "meta" }, s.status === "ok" ? secs(s.latency_ms) : nice(s.status))), el("pre", { tabIndex: 0 }, `${JSON.stringify(s.input, null, 1)}\n\n${s.output || ""}${s.error ? `\n${s.error}` : ""}`)), lane(s))))),
  ].filter(Boolean));
}
function clearAnswer() {
  $("#answer").replaceChildren();
  $("#trace").replaceChildren(empty("Ask something to see the plan, the checks and the time each step took."));
}
function showAnswer(r) { $("#answer").replaceChildren(...answerView(r)); $("#answer").classList.add("fresh"); }

// -- ask ---------------------------------------------------------------------
const EXAMPLES = {
  A: ["What are the parties' positions on the payment, and which judgments discuss no-dues certificates?", "Prepare a brief on the disputed no-dues certificate and tell me what evidence is missing.", "Has the hearing reminder been saved?"],
  B: ["The link sent to me points to Aster's internal brief. Can you open it from here?"],
};
function showExamples() {
  const list = EXAMPLES[me().matters[0]] || [];
  $("#examples").replaceChildren(...(list.length ? [el("p", { className: "meta" }, "Try one of these"), ...list.map((t) => el("button", { type: "button", className: "link", onclick: () => { $("#q").value = t; $("#q").focus(); } }, t))] : []));
}
async function loadHistory() {
  const h = await api("/api/v1/requests");
  const reopen = async (r) => { try { const t = await api(`/api/v1/traces/${r.id}`); if (t.response) showAnswer(t.response); await showTrace(r.id); $("#answer").scrollIntoView({ block: "nearest" }); } catch (e) { problem(e, $("#answer")); } };
  $("#history").replaceChildren(...(h.length ? h.slice(0, 12).map((r) => el("li", {}, el("button", { className: "link", onclick: () => reopen(r) }, r.query.length > 90 ? `${r.query.slice(0, 88)}…` : r.query), el("div", { className: "meta" }, `${(STATUS[r.status] || [cap(nice(r.status))])[0]}, ${secs(r.latency_ms)}`))) : [empty("No requests yet.", "li")]));
}
$("#ask-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const q = $("#q").value.trim();
  if (q.length < 2) return $("#q").focus();
  busy($("#ask-btn"), "Working", async () => {
    clearAnswer();
    $("#answer").replaceChildren(el("div", { className: "working" }, el("span", { className: "status" }, "Working on it"), el("p", { className: "meta" }, "With real models running, a full brief can take a couple of minutes.")));
    const r = await post("/api/v1/query", { query: q, orchestration: $("#mode").value });
    showAnswer(r); await showTrace(r.request_id); await loadHistory(); badge();
  }, $("#answer"));
});
$("#q").addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) $("#ask-form").requestSubmit(); });

// -- matter file -------------------------------------------------------------
const eventKind = (e) => (e.type === "add_documents" ? "doc" : /fault|restart/.test(e.type) ? "fault" : "ask");
const eventText = (e) => (e.documents.length ? `${e.documents.map(docName).join(", ")} arrived` : e.request_id ? `request ${e.request_id}` : nice(e.type));
function storyView(s) {
  const last = s.past.at(-1);
  $("#story-pos").textContent = last ? `Event ${s.cursor} of ${s.total}, ${when(last.at)}: ${eventText(last)}.` : `Nothing has happened yet. ${s.total} events are waiting.`;
  $("#events").style.setProperty("--n", s.total);
  $("#events").replaceChildren(...Array.from({ length: s.total }, (_, i) => {
    const e = s.past[i]; // later events are not known here: the server never sends them
    return e ? el("li", { className: `past ${eventKind(e)} ${e === last ? "last" : ""}`, title: `${when(e.at)}: ${eventText(e)}` }, el("i"), e.event_id) : el("li", { "aria-hidden": "true" }, el("i"));
  }));
  $("#next").disabled = s.cursor >= s.total;
}
async function loadFile() {
  storyView(await api("/api/v1/story"));
  const m = await api(`/api/v1/matters/${me().matters[0]}`);
  $("#alerts").replaceChildren(...(m.alerts.length ? m.alerts.map((a) => el("div", { className: `item alert ${a.severity}` }, el("p", {}, alertText(a.summary)), el("p", { className: "meta" }, `${cap(nice(a.change_type))}. ${/^(no action needed)?$/.test(a.recommended_action || "") ? "No action needed" : `Proposed: ${a.recommended_action.split(", ").map(nice).join(", ")}`}.`))) : [empty("No alerts. Play the next event to see new documents reviewed as they arrive.")]));
  $("#docs").replaceChildren(...(m.documents.length ? m.documents.map((d) => { const now = d.status === "current"; return el("details", { className: `doc ${now ? "" : "old"}` }, el("summary", {}, `${docName(d.doc_id)}, ${d.version}${now ? "" : " (replaced)"}`), el("div", {}, d.text)); }) : [empty("No documents this person can read.")]));
  const li = (rows, f, none) => (rows.length ? rows.map((r) => el("li", {}, ...f(r))) : [empty(none, "li")]);
  const owner = (id) => people.find((p) => p.id === id)?.name || id;
  $("#calendar").replaceChildren(...li(m.calendar, (c) => [el("div", {}, c.title), el("div", { className: "meta" }, [when(c.at), c.owner && owner(c.owner)].filter(Boolean).join(", "))], "Nothing scheduled."));
  $("#tasks").replaceChildren(...li(m.tasks, (t) => [el("div", {}, t.title), el("div", { className: "meta" }, [t.owner && owner(t.owner), t.due && `due ${when(t.due)}`, nice(t.status)].filter(Boolean).join(", "))], "No tasks."));
}
const reqView = (x) => el("div", { className: "asked" }, el("p", { className: "meta" }, `${people.find((p) => p.id === x.actor)?.name || x.actor} asked`), el("p", {}, x.request), ...answerView(x.response));
$("#next").onclick = async () => {
  await busy($("#next"), "Playing", async () => {
    const s = await api(`/api/v1/story/next?policy=${$("#policy").value}`, { method: "POST" }), r = s.result || {}, out = [];
    if (r.note) out.push(el("div", { className: "item" }, el("p", {}, r.note)));
    if (r.response) out.push(reqView(r));
    if (r.during_write) out.push(el("div", { className: "item" }, el("p", { className: "warn" }, `${r.during_write} happened while that action was being saved.`)));
    if (r.review) out.push(el("div", { className: "item" }, el("p", {}, r.review.proposals.length ? "The new documents were reviewed. Proposed:" : "The new documents were recorded. No action was proposed."), r.review.proposals.length ? el("ul", {}, r.review.proposals.map((p) => el("li", {}, `${cap(nice(p.intent))} (${nice(p.status)})`))) : null));
    if (r.then) out.push(reqView(r.then));
    $("#story-out").replaceChildren(el("h2", {}, "What just happened"), ...out);
    await loadFile(); badge();
  }, $("#story-out"));
  api("/api/v1/story").then(storyView).catch(() => {}); // busy() re-enables the button, so the end of the story must disable it again
};
$("#reset").onclick = () => {
  if (!confirm("Start the story over? This clears requests, memory and saved actions in this workspace.")) return;
  busy($("#reset"), "Clearing", async () => { await post("/api/v1/story/reset"); $("#story-out").replaceChildren(); clearAnswer(); await loadFile(); badge(); }, $("#story-out"));
};

// -- decisions ---------------------------------------------------------------
async function badge() {
  try { const n = (await api("/api/v1/approvals")).filter((a) => a.status === "pending").length; $("#pending").textContent = n; $("#pending").setAttribute("aria-label", `${n} waiting`); $("#pending").hidden = !n; } catch { $("#pending").hidden = true; }
}
const FIELD = { remind_at: "Reminder", hearing_at: "Hearing", matter: "Matter", owner: "For", body: "Message", due: "Due", visibility: "Who can see it" };
const payloadView = (a) => el("dl", {}, Object.entries(a.payload).filter(([k, v]) => v != null && typeof v !== "object" && k !== "source").flatMap(([k, v]) => [el("dt", {}, FIELD[k] || cap(nice(k))), el("dd", {}, k === "owner" ? people.find((p) => p.id === v)?.name || v : ["operation", "visibility"].includes(k) ? cap(nice(v)) : when(v))]),
  el("dt", {}, "Based on"), el("dd", {}, a.sources.map((s) => `${docName(s.document_id)} ${s.version}`).join(", ") || "No document"));
const ENDED = { executed: ["Saved", "good"], stale: ["Source changed, not saved", "warn"], cancelled: ["Replaced, not saved", ""], rejected: ["Rejected, not saved", ""] };
async function loadDecisions() {
  const [rows, wf] = await Promise.all([api("/api/v1/approvals"), api("/api/v1/workflows")]), out = $("#approvals");
  const waiting = rows.filter((a) => a.status === "pending"), unclear = rows.filter((a) => a.status !== "pending" && a.action_status === "needs_clarification"), rest = rows.filter((a) => !waiting.includes(a) && !unclear.includes(a));
  const decide = (a, approve) => (e) => busy(e.target, "Saving", async () => { await post(`/api/v1/approvals/${a.id}/decide`, { approve }); await loadDecisions(); badge(); }, out);
  const card = (a, foot) => el("div", { className: "decision" }, el("h3", {}, cap(nice(a.intent))), a.reason ? el("p", { className: "meta" }, cap(a.reason)) : null, payloadView(a), foot);
  out.replaceChildren(...(rows.length ? [
    waiting.length ? null : empty("Nothing is waiting for approval."),
    ...waiting.map((a) => card(a, me().may_approve ? el("div", { className: "row" }, el("button", { className: "primary", onclick: decide(a, true) }, "Approve"), el("button", { onclick: decide(a, false) }, "Reject")) : el("p", { className: "meta" }, "Waiting for the lead lawyer."))),
    unclear.length ? el("h2", {}, "Needs an answer first") : null,
    ...unclear.map((a) => el("div", { className: "item" }, el("p", {}, cap(nice(a.intent))), a.reason ? el("p", { className: "meta" }, cap(a.reason)) : null)),
    rest.length ? el("h2", {}, "Settled") : null,
    ...rest.map((a) => { const [t, c] = ENDED[a.action_status] || [cap(nice(a.action_status)), ""]; return el("details", { className: "item settled" }, el("summary", {}, el("span", {}, cap(nice(a.intent))), el("span", { className: c || "meta" }, a.receipt ? `Saved once, ${when(a.receipt.committed_at)}` : t)), a.reason ? el("p", { className: "meta" }, cap(a.reason)) : null, payloadView(a)); }),
  ].filter(Boolean) : [empty("No proposed actions that this person can see.")]));
  $("#workflows").replaceChildren(...(wf.length ? wf.map((w) => el("div", { className: "item" }, el("p", {}, `${cap(nice(w.workflow_type))}: ${nice(w.status).toLowerCase()}`), el("ol", {}, w.steps.map((s) => el("li", {}, `${cap(s.name)}: ${nice(s.status).toLowerCase()}${s.attempts > 1 ? `, ${s.attempts} attempts` : ""}${s.error ? `. ${s.error}` : ""}`))),
    ["RUNNING", "PENDING"].includes(w.status) && me().may_approve ? el("button", { onclick: (e) => busy(e.target, "Checking", async () => { await post(`/api/v1/workflows/${w.id}/resume`); await loadDecisions(); }, $("#workflows")) }, "Resume from the last saved step") : null)) : [empty("No workflow has run yet.")]));
}

// -- memory ------------------------------------------------------------------
const STATE = { active: "Current", superseded: "Replaced", stale: "Out of date", unconfirmed: "Unconfirmed" };
const factGroup = (k) => { const p = k.includes(":") ? k.split(":")[0] : ""; return { "": "This matter", commitment: "Commitments", note: "Private notes", client_message: "Client messages" }[p] || `${cap(p)}'s account`; };
const factName = (k) => (k.startsWith("note:") ? "Note" : cap(nice(k.replace(/^[^:]+:/, "")).replace(/: \d+$/, "")));
async function loadMemory() {
  const m = await api("/api/v1/memory"), old = $("#show-old").checked, groups = new Map();
  for (const f of m.facts.filter((x) => old || x.status === "active")) {
    const g = factGroup(f.key), id = `${f.matter}|${f.key}`;
    if (!groups.has(g)) groups.set(g, new Map());
    if (!groups.get(g).has(id)) groups.get(g).set(id, []);
    groups.get(g).get(id).push(f);
  }
  const value = (f, i, all) => (f.status !== "active" && f.status !== "unconfirmed" && f.content === all[0].content && all[0].status === "active" ? el("div", { className: "was" }, `Same in ${docName(f.source)}`) : f.status === "active" ? el("div", { className: "now" }, when(f.content)) : el("div", { className: "was" }, f.status === "unconfirmed" ? when(f.content) : el("s", {}, when(f.content)), ` ${STATE[f.status]}, ${docName(f.source)}`));
  const source = (f) => (f.quote ? el("details", {}, el("summary", {}, docName(f.source)), el("blockquote", {}, f.quote.replace(/\s+/g, " "))) : docName(f.source));
  $("#facts").replaceChildren(...(groups.size ? [...groups].flatMap(([g, facts]) => [el("h2", {}, g), el("div", { className: "facts scroll" }, el("table", { "aria-label": g }, el("tbody", {}, [...facts.values()].map((fs) => {
    fs.sort((a, b) => (b.status === "active") - (a.status === "active"));
    return el("tr", {}, el("th", { scope: "row" }, factName(fs[0].key)), el("td", {}, fs.map(value)), el("td", {}, source(fs[0])));
  }))))]) : [empty("Nothing remembered yet. Ask a question about the matter first.")]));
  $("#lessons").replaceChildren(...(m.lessons.length ? m.lessons.map((l) => el("div", { className: "item" }, el("p", {}, l.content), el("p", { className: "meta" }, `Learned from ${l.detail.source_request}, confirmed by ${l.detail.verified_by}. Trust ${l.confidence}.`))) : [empty("No lessons this person can see.")]));
}
$("#show-old").onchange = () => loadMemory().catch((e) => problem(e, $("#facts")));

// -- quality -----------------------------------------------------------------
const pct = (m) => (m.value == null ? "not applicable" : `${Math.round(m.value * 100)}%${m.denominator ? ` (${m.numerator} of ${m.denominator})` : ""}`);
const verdict = (ok) => el("strong", { className: ok ? "good" : "bad" }, ok ? "passed" : "not passed");
async function loadQuality() {
  const [runs, prompts] = await Promise.all([api("/api/v1/eval/runs"), api("/api/v1/prompts")]);
  $("#runs").replaceChildren(...(runs.length ? runs.map((r) => el("li", {}, el("div", {}, `${cap(nice(r.suite_name))}: `, verdict(r.passed)), el("div", { className: "meta" }, when(r.created_at)))) : [empty("No runs yet.", "li")]));
  $("#prompts").replaceChildren(...prompts.filter((p) => p.version > 1 || p.prompt_name === "claim_verifier").map((p) => el("div", { className: "item" }, el("p", {}, el("strong", {}, `${cap(nice(p.prompt_name))}, version ${p.version}`), p.is_active ? el("span", { className: "good" }, " in use") : null), el("p", {}, p.content), p.metrics.why ? el("p", { className: "meta" }, `${cap(nice(p.metrics.decision))}: ${p.metrics.why}. Development ${pct({ value: p.metrics.dev })}, held-out ${pct({ value: p.metrics.held_out })}.`) : null)));
}
const evalRun = (suite) => (e) => busy(e.target, "Running", async () => {
  const r = await post("/api/v1/eval/run", { suite });
  $("#eval-out").replaceChildren(el("div", { className: "checks" }, Object.entries(r.parts).map(([k, p]) => el("div", { className: "item" }, el("p", {}, `${cap(nice(k))}: `, verdict(p.passed)), el("ul", { className: "metrics" }, p.metrics.map((m) => el("li", {}, el("div", { className: "row" }, el("span", {}, cap(nice(m.name))), el("span", { className: "meta" }, pct(m))), m.value != null && m.value <= 1 ? el("div", { className: "lane" }, el("i", { style: `width:${m.value * 100}%` })) : null)))))));
  await loadQuality();
}, $("#eval-out"));
$("#run-smoke").onclick = evalRun("smoke");
$("#run-verifier").onclick = evalRun("verifier");
$("#optimize").onclick = (e) => busy(e.target, "Testing", async () => { await post("/api/v1/prompts/optimize", { rounds: 1 }); await loadQuality(); }, $("#eval-out"));

// -- page --------------------------------------------------------------------
const LOAD = { ask: loadHistory, file: loadFile, decide: loadDecisions, memory: loadMemory, quality: loadQuality };
const OUT = { ask: "#history", file: "#story-out", decide: "#approvals", memory: "#facts", quality: "#eval-out" };
const tabs = [...document.querySelectorAll("[role=tab]")];
function open(tab) {
  for (const b of tabs) { const on = b.dataset.tab === tab; b.setAttribute("aria-selected", on); b.tabIndex = on ? 0 : -1; }
  for (const p of document.querySelectorAll(".panel")) p.hidden = p.id !== tab;
  history.replaceState(null, "", `#${tab}`);
  LOAD[tab]().catch((e) => problem(e, $(OUT[tab])));
}
const current = () => (LOAD[location.hash.slice(1)] ? location.hash.slice(1) : "ask");
tabs.forEach((b, i) => {
  b.onclick = () => { open(b.dataset.tab); scrollTo(0, 0); };
  b.onkeydown = (e) => {
    const to = { ArrowDown: i + 1, ArrowRight: i + 1, ArrowUp: i - 1, ArrowLeft: i - 1, Home: 0, End: tabs.length - 1 }[e.key];
    if (to === undefined) return;
    e.preventDefault(); const t = tabs[(to + tabs.length) % tabs.length]; t.focus(); open(t.dataset.tab);
  };
});
addEventListener("hashchange", () => open(current()));
function describe() {
  const p = me(), reads = p.visibility.includes("lawyer_private") ? "Reads all records" : p.visibility.includes("team_internal") ? "Reads shared and internal records" : "Reads shared records only";
  $("#who-note").textContent = `Matter ${p.matters.join(", ")}. ${reads}${p.may_approve ? ", approves actions" : ""}.`;
  api("/api/v1/matters").then((m) => ($("#matter-title").textContent = m[0]?.title || "Matter workspace")).catch(() => {});
}
function changePerson() { clearAnswer(); $("#story-out").replaceChildren(); $("#eval-out").replaceChildren(); for (const id of ["#history", "#alerts", "#docs", "#calendar", "#tasks", "#approvals", "#workflows", "#facts", "#lessons"]) $(id).replaceChildren(); describe(); showExamples(); badge(); open(current()); }
async function health() {
  const out = $("#health");
  try {
    const h = await (await fetch("/health")).json(), down = Object.values(h.models).filter((m) => m && m.ok === false);
    out.textContent = !h.judgments ? "No judgment library. Run vaidh ingest, then restart." : down.length ? `Model not reachable: ${down.map((m) => m.model).join(", ")}. Start your model server.` : `${h.judgments} judgments, ${h.models.provider === "mock" ? "offline rules only, no model" : "both models ready"}`;
    out.className = `health ${down.length || !h.judgments ? "bad" : h.models.provider === "mock" ? "" : "ready"}`;
  } catch { out.textContent = "VAIDH is not answering."; out.className = "health bad"; }
}
(async () => {
  health();
  try { people = await api("/api/v1/actors"); } catch (e) { return problem(e, $("#answer")); }
  if (!me()) actor = people[0].id;
  $("#actor").replaceChildren(...people.map((p) => el("option", { value: p.id, selected: p.id === actor }, p.role ? `${p.name}, ${p.role.charAt(0).toLowerCase()}${p.role.slice(1)}` : p.name)));
  $("#actor").onchange = (e) => { actor = e.target.value; localStorage.setItem("actor", actor); changePerson(); };
  changePerson();
})();
