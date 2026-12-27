// What each check found on one claim, in words.
import { el, nice, plural } from "./dom.js";
import { fold, tag } from "./ui.js";

/** [words when it passes, words when it does not, the value that passes] */
const CHECKS = {
  spans_exact: ["The quotation matches the judgment word for word", "The quotation does not match the judgment", true],
  numbers_ok: ["Every number in the claim is in the passage", "A number in the claim is not in the passage", true],
  drops_condition: ["The word rule spotted no missing condition", "The claim leaves out a condition in the passage", false],
  argument_as_holding: ["Rests on the court's words, not a party's argument", "The passage records an argument, not a holding", false],
  outcome_only: ["The passage states a rule, not only who won", "The passage only records who won", false],
  words_found: ["The words the model relied on are in the passage", "The words the model relied on are not in the passage", true],
  argument_as_fact: ["Does not tell a party's argument as fact", "Tells a party's argument as fact", false],
  universal_claim: ["Does not claim always or never", "Uses an absolute word such as always or never", false],
};

const CHANGE = { condition_dropped: "a condition was left out", scope_widened: "it says more than the passage", speaker_changed: "the wrong speaker", detail_changed: "a name, number or detail differs", fact_added: "a fact was added", meaning_reversed: "the meaning is reversed", different_subject: "a different subject" };

export function checkList(raw = {}, open = false) {
  const checks = { ...raw }, sound = checks.words_found && checks.change === "none";
  // The engine lets a reading with real deciding words outrank these two word-matching guesses, so do not show them as warnings.
  if (sound) for (const guess of ["drops_condition", "universal_claim"]) if (checks[guess]) delete checks[guess];
  // Nor say that nothing was left out in the same list where the model found what was.
  if (checks.words_found && CHANGE[checks.change]) for (const guess of ["drops_condition", "universal_claim", "argument_as_fact"]) if (checks[guess] === false) delete checks[guess];
  const rows = Object.entries(CHECKS).filter(([k]) => typeof checks[k] === "boolean").map(([k, [yes, no, good]]) => el("li", {}, tag(checks[k] === good ? yes : no, checks[k] === good ? "good" : "warn")));
  if (checks.model_verdict) rows.push(el("li", {}, tag(`The model's own reading: ${nice(checks.model_verdict)}`, checks.model_verdict === "supported" ? "good" : "warn")));
  if (CHANGE[checks.change]) rows.push(el("li", {}, tag(`The model found a change: ${CHANGE[checks.change]}`, "warn")));
  if (checks.missing_condition) rows.push(el("li", {}, "What the claim leaves out: ", el("q", {}, checks.missing_condition)));
  if (checks.model_silent) rows.push(el("li", {}, tag("The model did not answer, so simple rules checked this claim", "warn")));
  if (checks.words_found) rows.push(el("li", {}, "Deciding words: ", el("q", {}, checks.deciding_words)));
  if (checks.note) rows.push(el("li", {}, tag(checks.note, "warn")));
  const list = el("ul", { className: "checks" }, rows);
  return !rows.length ? null : open ? list : fold(`${plural(rows.length, "check")} on this claim`, list);
}
