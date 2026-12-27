// Try to fool it: a person changes a true claim, or VAIDH attacks its own.
import { $, el, plural } from "./dom.js";
import { api, busy, post } from "./api.js";
import { checkList } from "./checks.js";
import { caseName, quote, skeleton, tag } from "./ui.js";

const OUTCOME = {
  accepted: ["Accepted", "good", "VAIDH says the passage supports this claim."],
  doubted: ["Sent to a person", "warn", "VAIDH will not vouch for this claim. A lawyer must read the passage."],
  rejected: ["Not accepted", "bad", "VAIDH says the passage does not support this claim."],
  not_measured: ["No result", "warn", "The model did not answer, so this claim was not tested. It may be busy, or its request limit for today may be used up."],
};
const RULES = "Simple rules read this, not the AI model. They are much easier to fool.";
const place = ({ document_id, start, end }) => ({ document_id, start, end });

// ---------------------------------------------------------------- VAIDH attacks a claim

export function attackView(r) {
  const missed = r.tried - r.caught, silent = r.unmeasured ? ` ${plural(r.unmeasured, "version")} got no answer from the model and ${r.unmeasured === 1 ? "is" : "are"} not counted.` : "";
  const words = { accepted: ["Let through", "bad"], doubted: ["Caught, sent to a person", "good"], rejected: ["Caught", "good"], not_measured: ["No result", "warn"] };
  return el("div", { className: "attack" },
    el("p", { className: "outcome" }, r.tried ? `Caught ${r.caught} of ${plural(r.tried, "false version")}.${silent}` : r.versions.length ? `Nothing was measured.${silent}` : "No false version could be made from this claim by the fixed rules."),
    r.original.outcome === "accepted" ? null : el("p", { className: "problem" }, r.original.outcome === "not_measured" ? "The model did not answer for the true claim, so this score says little." : "VAIDH did not accept the true claim either, so catching the false ones proves little."),
    r.original.read_by === "rules" ? el("p", { className: "meta" }, RULES) : null,
    el("ol", { className: "attacks" }, r.versions.map((v) => el("li", {}, el("div", {}, el("b", {}, v.label), el("p", {}, v.claim), v.checks.words_found ? el("p", { className: "meta" }, "Deciding words: ", el("q", {}, v.checks.deciding_words)) : null), tag(...words[v.outcome])))),
    missed ? el("p", { className: "meta" }, "Read what was let through. A changed claim can sometimes still be true.") : null);
}

/** Under a finding in a real answer. */
export function attackButton(claim) {
  const out = el("div", { "aria-live": "polite" });
  const b = el("button", { type: "button", className: "small", onclick: () => busy(b, "Attacking", async () => {
    out.replaceChildren(attackView(await post("/api/v1/challenge/attack", { claim: claim.text, evidence: claim.evidence.slice(0, 4).map(place) })));
  }, out) }, "Attack this claim");
  return el("div", {}, el("p", {}, b), out);
}

// ---------------------------------------------------------------- a person attacks a claim

let examples = [], at = 0;
const score = () => JSON.parse(sessionStorage.getItem("fooled") || '{"tried":0,"fooled":0}');
function showScore() {
  const s = score();
  $("#ch-score").textContent = s.tried ? `You have judged ${plural(s.tried, "result")}. VAIDH was wrong in ${s.fooled}.` : "Nothing judged yet. After each result, say if VAIDH was right.";
}

function ask() {  // only the person knows if their claim was true, so only they can say who won
  const box = el("div", { className: "row judge", role: "group", "aria-label": "Was VAIDH right?" }, el("span", {}, "Was VAIDH right?"));
  const say = (fooled) => el("button", { type: "button", onclick: () => {
    const s = score();
    sessionStorage.setItem("fooled", JSON.stringify({ tried: s.tried + 1, fooled: s.fooled + fooled }));
    box.replaceChildren(el("span", { tabIndex: -1 }, fooled ? "You fooled it. That is counted below." : "Counted below."));
    box.firstChild.focus();
    showScore();
  } }, fooled ? "No, it was wrong" : "Yes");
  box.append(say(0), say(1));
  return box;
}

function showResult(r) {
  const [words, tone, meaning] = OUTCOME[r.outcome];
  $("#ch-out").replaceChildren(el("h2", {}, "Result"), el("p", { className: "tried" }, r.claim), el("p", {}, tag(words, tone)), el("p", { className: "lead" }, meaning), r.read_by === "rules" && !r.checks.model_silent ? el("p", { className: "meta" }, RULES) : "", checkList(r.checks, true) || "", r.outcome === "not_measured" ? "" : ask());
}

function showExample() {
  const x = examples[at], claim = $("#ch-claim");
  $("#ch-passage").replaceChildren(el("div", { className: "src" }, el("blockquote", {}, quote(x.passage.quote)), el("cite", {}, caseName(x.passage.title), `, characters ${x.passage.start} to ${x.passage.end}`)));
  claim.value = x.claim;
  help();
  $("#ch-out").replaceChildren();
  $("#ch-ideas").replaceChildren(...x.alterations.map((a) => el("button", { type: "button", onclick: () => { claim.value = a.claim; help(); claim.focus(); } }, a.label)), el("button", { type: "button", onclick: () => { claim.value = x.claim; help(); claim.focus(); } }, "Put the true claim back"));
}

function help(words = "This claim is true to the passage. Change it, or pick a change below.", bad = false) {
  $("#ch-help").textContent = !bad && examples[at] && $("#ch-claim").value.trim() !== examples[at].claim ? "You changed the claim. Check it to see if VAIDH notices." : words;
  $("#ch-help").className = `field-note${bad ? " bad" : ""}`;
  bad ? $("#ch-claim").setAttribute("aria-invalid", "true") : $("#ch-claim").removeAttribute("aria-invalid");
}

export async function loadChallenge() {
  showScore();
  if (examples.length) return;
  $("#ch-passage").replaceChildren(skeleton());
  const r = await api("/api/v1/challenge"), m = r.measured;
  examples = r.examples;
  $("#ch-measured").textContent = m ? `In our own test on unseen claims, ${m.model} accepted ${m.wrong_accepted[0]} of ${m.wrong_accepted[1]} wrong claims and ${m.right_accepted[0]} of ${m.right_accepted[1]} right ones. It can be fooled.` : "";
  for (const b of $("#ch-form").querySelectorAll("button")) b.disabled = !examples.length;
  if (!examples.length) return $("#ch-passage").replaceChildren(el("p", { className: "problem" }, "The judgment library is not loaded. Run vaidh ingest, then open this page again."));
  showExample();
}

$("#ch-claim").addEventListener("input", () => help());
$("#ch-next").onclick = () => { at = (at + 1) % examples.length; showExample(); };
$("#ch-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const claim = $("#ch-claim").value.trim();
  if ($("#ch-check").disabled) return;
  if (claim.length < 8) { help("Write a claim of at least a few words.", true); return $("#ch-claim").focus(); }
  const x = examples[at];
  await busy($("#ch-check"), "Checking", async () => { const r = await post("/api/v1/challenge", { claim, evidence: [place(x.passage)] }); if (x === examples[at]) showResult(r); }, $("#ch-out"));
});
$("#ch-attack").onclick = async (event) => {
  const x = examples[at];
  await busy(event.target, "Attacking", async () => { const r = await post("/api/v1/challenge/attack", { claim: x.claim, evidence: [place(x.passage)] }); if (x === examples[at]) $("#ch-out").replaceChildren(el("h2", {}, "VAIDH attacked the true claim"), attackView(r)); }, $("#ch-out"));
};
