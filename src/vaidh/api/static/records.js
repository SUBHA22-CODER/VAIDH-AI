// Views of the matter's own records: accounts, changes, documents, alerts and actions.
import { $, dates, el, factName, flat, nice, plural, source, title } from "./dom.js";
import { busy, me, personName, post, toast } from "./api.js";
import { answerView } from "./answer.js";
import { empty, quote, tag } from "./ui.js";

const PARTYLESS = ["commitment", "hearing", "client_message", "note"];
export const OLD = ["superseded", "stale"];

/** Puts what each side says next to each other. Everything shown comes from stored facts. */
export function accountsView(facts) {
  const sided = facts.map((f) => ({ ...f, party: f.key.split(":")[0], topic: f.key.split(":").slice(1).join(":") })).filter((f) => f.topic && !PARTYLESS.includes(f.party));
  const parties = [...new Set(sided.map((f) => f.party))];
  if (!parties.length) return [el("h2", {}, "The two accounts"), empty("Nothing has been read yet. ", el("a", { href: "#research" }, "Ask the first question"), ", and what each side says appears here.")];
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

/** A value that differs between two versions of its source, with the exact words of both. */
export function changesView(facts) {
  const pairs = facts.filter((f) => f.status === "active").map((now) => [facts.find((f) => f.key === now.key && OLD.includes(f.status) && f.content !== now.content), now]).filter(([old]) => old);
  if (!pairs.length) return [];
  const side = (f, cls) => el("div", { className: cls }, el("p", { className: "value" }, dates(f.content)), f.quote ? el("p", {}, quote(f.quote)) : null, el("p", { className: "meta" }, source(f.source)));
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

export function showDocument(doc, facts, button) {
  for (const b of document.querySelectorAll("#docs button")) b === button ? b.setAttribute("aria-current", "true") : b.removeAttribute("aria-current");
  const quotes = facts.filter((f) => f.source === `${doc.doc_id}:${doc.version}` && f.quote).map((f) => f.quote);
  $("#doc").replaceChildren(
    el("h3", {}, source(`${doc.doc_id}:${doc.version}`)),
    el("p", { className: "meta" }, `${title(doc.kind)}, received ${dates(doc.delivered_at)}. ${quotes.length ? "Highlighted words are where stored facts came from." : "No stored fact comes from this document yet."}`),
    el("div", { className: "text" }, highlighted(reflow(doc.text), quotes)));
}

/** "matter-a-response v2: horizon:payment_date is 2026-03-30; ..." becomes a heading and at most three points. */
export function alertView(a) {
  const [, id, version, rest] = a.summary.match(/^(\S+) v(\d+): ([\s\S]*)$/) || [null, "", "", a.summary];
  const points = rest.split(/;\s+(?=[a-z_]+(?::| is | changed ))/).map((p) => title(dates(p).replace(/^\w+:evidence_gap:\d+ is /, "Still missing: ").replace(/^client_message:|^commitment:/, "").replace(/ is says /, ": ").replace(/^(\w+):(\w+)/, (_, who, what) => `${title(who)} ${nice(what)}`)));
  return [el("div", {}, a.severity === "high" ? tag("High. ", "warn") : null, el("b", {}, id ? `${source(id)}, version ${version}` : "Alert")),
    points.slice(0, 3).map((p) => el("div", {}, p)), points.length > 3 ? el("div", { className: "meta" }, `and ${points.length - 3} more`) : null,
    el("div", { className: "meta" }, a.recommended_action ? `Recommended: ${a.recommended_action.split(", ").map(nice).join(", ")}` : "No action needed")];
}

const storyAnswer = (x) => el("div", { className: "result" }, el("p", { className: "meta" }, `${personName(x.actor)} asked`), el("h2", {}, x.request), answerView(x.response, "Timeline events use the limit set by VAIDH_MAX_MODEL_CALLS. To go further, ask the same question in Research."));

export function storyResult(r) {
  const out = [];
  if (r.hidden) out.push(el("p", { className: "result" }, `This event was handled for ${r.asked_by}, who may read things that ${me().name} may not. `
    + (r.type === "deliver_request" ? `To read the answer, choose ${r.asked_by} under Working as, then look in the earlier questions on the Research page.` : `To see the outcome, choose ${r.readers.join(" or ")} under Working as.`)));
  if (r.note) out.push(el("p", { className: "result" }, r.note));
  if (r.response) out.push(storyAnswer(r));
  if (r.during_write) out.push(el("p", {}, tag(`Event ${r.during_write} happened while that action was being saved`, "warn")));
  if (r.review) out.push(reviewView(r.review));
  if (r.then) out.push(storyAnswer(r.then));
  return out;
}

export function reviewView(review) {
  const found = review.proposals || [];
  return el("div", { className: "result" }, review.incomplete ? el("p", { className: "problem" }, review.incomplete) : null,
    el("p", {}, el("b", {}, found.length ? `New documents arrived. The review proposed ${plural(found.length, "action")}.` : "New documents were recorded. No action was proposed.")),
    found.length ? [el("ul", {}, found.map((p) => el("li", {}, `${title(p.intent)} (${nice(p.status)})`))), el("p", {}, el("a", { href: "#decisions" }, "Review them in Decisions"))] : null);
}

// ---------------------------------------------------------------- actions

const HIDE = ["matter", "source", "changed", "artifact"];  // the page and the line under the action already say these
const FIELD = { operation: "What it does", visibility: "Who can see it", remind_at: "Remind at", hearing_at: "Hearing", location: "Place", body: "Message" };
export const actionGroup = (a) => (a.receipt ? "saved" : a.status === "pending" ? "waiting" : a.action_status === "needs_clarification" ? "question" : "closed");
export function actionName(a) { const [kind, subject] = a.intent.split(":"); return title(kind) + (subject ? `: ${nice(subject)}` : ""); }
export function why(a) { return a.reason && a.reason !== "committed" ? title(a.reason.replace(/matter-\w-[\w-]+/, (id) => source(id).toLowerCase()).replace(/\bv(\d+)\b/, "version $1")) : ""; }

export function actionView(a, reload) {
  const group = actionGroup(a), fields = Object.entries(a.payload).filter(([k, v]) => v !== null && typeof v !== "object" && !HIDE.includes(k));
  const card = el("article", { className: `slip ${group}` }, el("h3", {}, actionName(a)));
  if (group !== "waiting") card.append(el("p", {}, tag({ question: "Needs an answer from a person", saved: "Saved once", closed: title(a.action_status) }[group], { question: "warn", saved: "good" }[group] || "")));
  if (group !== "closed") card.append(el("dl", {}, fields.map(([k, v]) => [el("dt", {}, FIELD[k] || title(k)), el("dd", {}, k === "owner" ? personName(v) : k === "operation" || k === "visibility" ? title(v) : dates(v))])));
  const based = a.sources.map((s) => source(`${s.document_id}:${s.version}`)).join("; ");
  card.append(el("p", { className: "meta" }, `${why(a) ? `${why(a)}. ` : ""}${based ? `Based on ${based}.` : "Not based on a document."}${a.receipt ? ` Receipt recorded ${dates(a.receipt.committed_at)} UTC.` : ""}${a.decision_note ? ` Note: ${flat(a.decision_note)}` : ""}`));
  if (group === "waiting" && me().may_approve) {
    const note = el("input", { maxLength: 1000, autocomplete: "off" }), buttons = [];
    const decide = (label, approve) => buttons[buttons.push(el("button", { type: "button", className: approve ? "primary" : "", onclick: async (e) => {
      buttons.forEach((b) => { b.disabled = true; });  // the other choice must not be possible while this one is saved
      const ok = await busy(e.target, "Saving", async () => {
        const r = await post(`/api/v1/approvals/${a.id}/decide`, { approve, note: note.value });
        const blocked = r.result?.status === "blocked";
        toast(!approve ? `Rejected: ${actionName(a)}` : blocked ? `Not saved: ${r.result.why}` : `Approved: ${actionName(a)}`, blocked ? "bad" : approve ? "good" : "");
      }, card);
      buttons.forEach((b) => { b.disabled = false; });
      if (ok) await reload();
    } }, label)) - 1];
    card.append(el("div", { className: "sign row" }, el("label", {}, "Note for the record (optional)", note), decide("Approve", true), decide("Reject", false)));
  } else if (group === "waiting") card.append(el("p", { className: "sign" }, tag("Waiting for the lead lawyer", "warn")));
  return card;
}
