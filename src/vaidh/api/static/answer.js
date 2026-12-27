// An answer: what the model drafted, kept apart from the words it rests on.
import { dates, el, flat, nice, plural, seconds, source, title } from "./dom.js";
import { caseName, empty, fold, ledger, quote, statusTag, tag } from "./ui.js";

const CLAIM = { verified: ["Passed the automatic checks", "good", "Read the passage before you rely on it."], hedged: ["Partly supported", "warn", "Keep the qualification."] };
const SIDES = [["supports", "Supports the proposition", "Findings"], ["opposes", "Against the proposition", "Contrary findings"], ["qualifies", "Conditions and limits", "Conditions and limits"]];
/** A judgment without a law report number carries its date instead. */
const cited = (e) => (/^\d{4}-\d\d-\d\d$/.test(e.citation || "") ? `decided ${dates(e.citation)}` : e.citation || "no citation");
/** Only an investigation has a proposition with two sides. A request for a brief is searched as it was written. */
const isProposition = (r) => Boolean(r?.proposition) && (r.proposition !== r.question || /\b(whether|always|never|cannot|prevents?|bars?|must)\b/i.test(r.proposition));
/** [words when it passes, words when it does not, the value that passes] */
const CHECKS = {
  spans_exact: ["The quotation matches the judgment word for word", "The quotation does not match the judgment", true],
  numbers_ok: ["Every number in the claim is in the passage", "A number in the claim is not in the passage", true],
  drops_condition: ["No condition in the passage was left out", "The claim leaves out a condition in the passage", false],
  argument_as_holding: ["Rests on the court's words, not a party's argument", "The passage records an argument, not a holding", false],
  outcome_only: ["The passage states a rule, not only who won", "The passage only records who won", false],
  words_found: ["The words the model relied on are in the passage", "The words the model relied on are not in the passage", true],
  argument_as_fact: ["Does not tell a party's argument as fact", "Tells a party's argument as fact", false],
  universal_claim: ["Does not claim always or never", "Uses an absolute word such as always or never", false],
};

/** The engine writes numbered headings and dashed points. Show them as headings and lists. */
function prose(raw) {
  const text = dates(raw.replace(/^(\s*(?:-\s+)?)([a-z]+):([a-z]+(?:_[a-z]+)+): /gm, (_, start, who, what) => `${start}${title(who)}, ${nice(what)}: `).replace(/\b(matter-\w-[\w-]+)[ :]v(\d+)/g, (_, id, v) => source(`${id}:v${v}`)));
  const box = el("div", { className: "draft" }, el("p", { className: "meta" }, "Drafted by VAIDH. This is analysis, not evidence."));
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

const CHANGE = { condition_dropped: "a condition was left out", scope_widened: "it says more than the passage", speaker_changed: "the wrong speaker", detail_changed: "a name, number or detail differs", fact_added: "a fact was added", meaning_reversed: "the meaning is reversed", different_subject: "a different subject" };

function checkList(raw = {}) {
  const checks = { ...raw }, sound = checks.words_found && checks.change === "none";
  // The engine lets a reading with real deciding words outrank these two word-matching guesses, so do not show them as warnings.
  if (sound) for (const guess of ["drops_condition", "universal_claim"]) if (checks[guess]) delete checks[guess];
  const rows = Object.entries(CHECKS).filter(([k]) => typeof checks[k] === "boolean").map(([k, [yes, no, good]]) => el("li", {}, tag(checks[k] === good ? yes : no, checks[k] === good ? "good" : "warn")));
  if (checks.model_verdict) rows.push(el("li", {}, tag(`The model's own reading: ${nice(checks.model_verdict)}`, checks.model_verdict === "supported" ? "good" : "warn")));
  if (CHANGE[checks.change]) rows.push(el("li", {}, tag(`The model found a change: ${CHANGE[checks.change]}`, "warn")));
  if (checks.model_silent) rows.push(el("li", {}, tag("The model did not answer, so simple rules checked this claim", "warn")));
  if (checks.words_found) rows.push(el("li", {}, "Deciding words: ", el("q", {}, checks.deciding_words)));
  if (checks.note) rows.push(el("li", {}, tag(checks.note, "warn")));
  return rows.length ? fold(`${plural(rows.length, "check")} on this claim`, el("ul", { className: "checks" }, rows)) : null;
}

const copy = (e) => el("button", { type: "button", className: "link", onclick: async (event) => {
  const b = event.target;
  const done = await navigator.clipboard?.writeText(`"${flat(e.quote)}" ${e.title}, ${cited(e)} (characters ${e.start} to ${e.end})`).then(() => true, () => false);
  b.textContent = done ? "Copied" : "Copying is blocked by the browser";
  setTimeout(() => { b.textContent = "Copy with citation"; }, 2500);
} }, "Copy with citation");

function claimView(claim, n) {
  const [words, tone, advice] = CLAIM[claim.status] || [nice(claim.status), "", ""];
  return el("article", { className: "claim", id: `claim-${n}`, tabIndex: -1, "aria-label": `Finding ${n}` },
    el("div", { className: "n", "aria-hidden": "true" }, n),
    el("div", { className: "say" }, el("p", {}, claim.text), el("p", {}, tag(words, tone)), el("p", { className: "meta" }, advice),
      claim.conflict ? el("p", {}, tag("Another finding points the other way", "warn")) : null, checkList(claim.checks)),
    el("div", { className: "srcs" }, claim.evidence.length ? claim.evidence.map((e) => el("div", { className: "src" }, el("blockquote", {}, quote(e.quote, true)),
      el("cite", {}, caseName(e.title), `, ${cited(e)}, characters ${e.start} to ${e.end}`), copy(e))) : tag("No passage was recorded for this claim", "bad")));
}

function jumpTo(n) {
  const c = document.getElementById(`claim-${n}`);
  document.querySelectorAll(".claim.found").forEach((x) => x.classList.remove("found"));
  c.classList.add("found");
  c.scrollIntoView({ block: "start" });
  c.focus({ preventScroll: true });
}

function findings(claims, research) {
  const two = isProposition(research), known = SIDES.map(([side, words, plain]) => [two ? words : plain, claims.filter((c) => c.stance === side)]), rest = claims.filter((c) => !SIDES.some(([s]) => s === c.stance));
  const groups = [...known, ["Other findings", rest]].filter(([, list]) => list.length);
  const numbered = new Map(groups.flatMap(([, list]) => list).map((c, i) => [c, i + 1]));
  const cases = new Map();
  for (const [c, n] of numbered) for (const e of c.evidence) (cases.get(e.title) || cases.set(e.title, { citation: cited(e), at: new Set() }).get(e.title)).at.add(n);
  return [
    el("h2", { id: "findings", tabIndex: -1 }, "Findings and the words they rest on"),
    two ? el("p", { className: "lead" }, `Tested proposition: ${research.proposition}`) : null,
    two && !claims.some((c) => c.stance === "opposes") ? el("p", {}, tag("No contrary finding passed checking. That is not proof that none exists.", "warn")) : null,
    el("ul", { className: "authorities", "aria-label": "Judgments cited" }, [...cases].map(([name, c]) => el("li", {}, el("span", {}, caseName(name), el("span", { className: "meta" }, ` ${c.citation}`)),
      el("span", { className: "row" }, [...c.at].map((n) => el("button", { type: "button", className: "link", "aria-label": `Go to finding ${n}`, onclick: () => jumpTo(n) }, `Finding ${n}`)))))),
    groups.map(([words, list]) => [el("h3", { className: "side" }, words, el("span", { className: "meta" }, plural(list.length, "finding"))), list.map((c) => claimView(c, numbered.get(c)))]),
  ];
}

/** What the search did, from the record of the investigation. */
function searchRecord(r) {
  const used = new Set((r.claims || []).flatMap((c) => c.evidence.map((e) => `${e.document_id}:${e.start}`))), pool = r.evidence_pool || [];
  const names = new Map(pool.map((p) => [p.document_id, p.title])), name = (id) => (names.has(id) ? caseName(names.get(id)) : el("span", { className: "id" }, id));
  return [
    pool.length ? fold(`${plural(pool.length, "retrieved passage")} from ${plural(names.size, "judgment")}`, pool.map((p) => el("div", { className: "src" }, el("p", { className: "passage" }, flat(p.quote)),
      el("p", { className: "meta" }, caseName(p.title), `, ${cited(p)}. ${used.has(`${p.document_id}:${p.start}`) ? "Used in a finding." : "Not used in a finding."}`)))) : null,
    r.enquiries?.length ? fold(`${plural(r.enquiries.length, "search", "searches")} made`, el("ol", {}, r.enquiries.map((q) => el("li", {}, `${q.enquiry.replace(/\bsc-[0-9a-f]+\b/g, (id) => names.get(id) || id)}: `, el("span", { className: "meta" }, q.unavailable ? `unavailable, ${q.unavailable}` : plural(q.new_passages, "new passage"))))),
      (r.reopened || []).map((o) => el("p", {}, `The search was reopened because ${o.why}. Findings went from ${o.findings_before} to ${o.findings_after}.`)), el("p", {}, `Why it stopped: ${r.stop_reason}.`)) : null,
    r.citations?.length ? fold(`${plural(r.citations.length, "citation")} followed`, el("ul", {}, r.citations.map((c) => el("li", {}, caseName(c.cited), el("span", { className: "meta" }, ", cited in "), name(c.from), ". ", tag(c.to ? "In the library" : "Not in the library", c.to ? "good" : ""))))) : null,
  ];
}

const offered = (list) => list.map((c) => el("div", { className: "claim" }, el("div", {}), el("div", { className: "say" }, el("p", {}, "The passage that was offered"), el("p", {}, tag(c.verdict === "supports" ? "Supports the claim" : "Does not support the claim", c.verdict === "supports" ? "good" : "bad")), el("p", { className: "meta" }, c.why), checkList(c.checks)),
  el("div", { className: "srcs" }, c.quote ? el("div", { className: "src" }, el("blockquote", {}, quote(c.quote)), el("cite", {}, caseName(c.title))) : null)));

/** What the findings add up to, counted from their recorded sides. The words of each finding stay with its passage. */
function outcome(claims, research) {
  if (!claims.length || !isProposition(research)) return null;
  const n = (side) => claims.filter((c) => c.stance === side).length, [pro, con, limit] = ["supports", "opposes", "qualifies"].map(n);
  const lead = con && pro ? "The judgments found point both ways." : con ? "The judgments found go against the proposition." : pro ? "The judgments found support the proposition." : "The judgments found only set conditions.";
  return el("p", { className: "outcome" }, `${lead} ${pro} for, ${con} against, ${limit} on conditions and limits.`);
}

export function answerView(r, retry = "Raise the model call limit under How to run it, then ask again.") {
  const use = r.usage, claims = r.claims || [], research = r.sections?.legal_research, withheld = research?.withheld || [], memory = r.memory_used || [], checked = r.sections?.check_passage?.checked || [];
  const text = claims.length ? r.answer.split("\n").filter((l) => !/^\s*-?\s*\[(verified|hedged)[^\]]*\]/.test(l)).join("\n").replace(/^(\d+\. Useful authorities)$/m, "$1\n   - Each one is shown below with its passage.") : r.answer;
  const cut = /model-call budget (\d+) reached/.exec(r.answer);
  return el("div", { className: "answer" },
    el("p", {}, statusTag(r.status), el("span", { className: "meta" }, ` in ${seconds(r.latency_ms)}, with ${plural(use.model_calls, "model call")} and ${plural(use.tool_calls, "tool call")}. `), el("a", { href: `#runs/${r.request_id}` }, "See how it ran"), claims.length ? [". ", el("button", { type: "button", className: "link", onclick: () => { const h = document.getElementById("findings"); h.scrollIntoView({ block: "start" }); h.focus({ preventScroll: true }); } }, `Go to ${plural(claims.length, "finding")}`)] : null),
    use.degraded_calls ? el("p", { className: "problem" }, `${plural(use.degraded_calls, "step")} ran on simple rules because the model did not answer. Treat the wording with more care.`) : null,
    cut ? el("p", { className: "problem" }, `The run used all ${cut[1]} model calls before it could finish${claims.length ? ". The findings it had checked by then are below" : ""}. ${retry}`) : null,
    outcome(claims, research),
    prose(text),
    claims.length ? findings(claims, research) : research ? empty("No claim passed checking, so none is shown.") : null,
    checked.length ? [el("h2", {}, "Offered passage"), offered(checked)] : null,
    withheld.length ? fold(`${plural(withheld.length, "claim")} held back because the evidence did not support ${withheld.length === 1 ? "it" : "them"}`, el("ul", {}, withheld.map((w) => el("li", {}, `${w.text} (${nice(w.status)})`)))) : null,
    research ? searchRecord(research) : null,
    memory.length ? fold(`${plural(memory.length, "remembered fact")} used`, el("dl", { className: "ledger" }, ledger(memory.map((m) => [nice(m.key), dates(m.content), source(m.source)])))) : null);
}
