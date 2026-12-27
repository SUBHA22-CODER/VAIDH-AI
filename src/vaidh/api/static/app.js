// Start-up, moving between pages, and the controls that stay on the page.
import { $, el, title } from "./dom.js";
import { api, busy, me, PersonChanged, post, state, toast } from "./api.js";
import { clearAnswers, follow, loadEvaluation, loadHistory, loadMatter, loadMemory, PAGES, setAsking, showAnswer, showHealth, showPending, suiteView } from "./pages.js";
import { reviewView, storyResult } from "./records.js";
import { confirmed } from "./ui.js";

const OLD_NAMES = { ask: "research", file: "matter", decide: "decisions", quality: "evaluation" };  // links saved before the redesign

function where() {
  const [name, ...rest] = location.hash.slice(1).split("/"), page = OLD_NAMES[name] || name;
  let detail = rest.join("/");
  try { detail = decodeURIComponent(detail); } catch { /* a damaged link: look the text up as it is, and say it was not found */ }
  return Object.hasOwn(PAGES, page) ? [page, detail] : ["overview", ""];
}

let shown = "";
async function open() {
  const [name, detail] = where(), page = document.querySelector(`[data-page="${name}"]`), moved = name !== shown;
  shown = name;
  closeMenu();
  for (const a of document.querySelectorAll("nav [data-tab]")) a.dataset.tab === name ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current");
  for (const p of document.querySelectorAll(".panel")) p.hidden = p !== page;
  document.title = `${document.querySelector(`nav [data-tab="${name}"]`).firstChild.textContent.trim()}, VAIDH`;
  if (moved) scrollTo({ top: 0, behavior: "instant" });
  page.querySelector(":scope > .problem")?.remove();
  page.classList.toggle("loading", !page.dataset.ready);  // headings wait for their content on the first visit, so nothing jumps
  try { await PAGES[name](detail); page.dataset.ready = "yes"; } catch (e) {
    if (e instanceof PersonChanged) return;
    page.querySelectorAll(".skeleton").forEach((s) => s.remove());
    page.querySelector(":scope > .problem")?.remove();
    const box = el("div", { className: "problem", role: "alert" }, el("div", {}, e.message), el("button", { type: "button", onclick: open }, "Try again"));
    page.querySelector(":scope > .hero, :scope > .band") ? page.querySelector(":scope > .hero, :scope > .band").after(box) : page.prepend(box);
  } finally { page.classList.remove("loading"); }
}
addEventListener("hashchange", open);

// ---------------------------------------------------------------- masthead

const menu = $("#menu"), drawer = $("#drawer");
function closeMenu() { drawer.classList.remove("open"); menu.setAttribute("aria-expanded", "false"); menu.textContent = "Menu"; }
menu.onclick = () => { const on = drawer.classList.toggle("open"); menu.setAttribute("aria-expanded", String(on)); menu.textContent = on ? "Close" : "Menu"; };
addEventListener("keydown", (e) => { if (e.key === "Escape" && drawer.classList.contains("open")) { closeMenu(); menu.focus(); } });
document.addEventListener("click", (e) => { if (!e.target.closest(".masthead")) closeMenu(); });

async function describePerson() {
  const p = me(), sees = p.visibility.includes("lawyer_private") ? "all records" : p.visibility.includes("team_internal") ? "shared and internal records" : "shared records only";
  $("#who-note").textContent = `${p.role}. Can read ${sees}${p.may_approve ? " and approve actions" : ""}.`;
  $("#actor").title = $("#who-note").textContent;
  $("#matter-title").textContent = (await api("/api/v1/matters"))[0]?.title || "";
}

$("#actor").onchange = (e) => {
  state.actor = e.target.value;
  localStorage.setItem("actor", state.actor);
  clearAnswers();
  describePerson().catch(() => {});  // a newer choice replaces this one
  showPending();
  const [name, detail] = where();
  if (detail && ["research", "runs"].includes(name)) history.replaceState(null, "", `#${name}`);  // a run belongs to one person
  open();
};

for (const photo of document.querySelectorAll(".photo")) {
  const gone = () => photo.classList.add("broken");  // the navy ground behind it keeps the text readable
  photo.complete && !photo.naturalWidth && photo.loading !== "lazy" ? gone() : photo.addEventListener("error", gone);
}

// ---------------------------------------------------------------- research

$("#q").addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); $("#ask-form").requestSubmit(); } });
$("#q").addEventListener("input", () => { if ($("#q").value.trim().length >= 2) { $("#q").removeAttribute("aria-invalid"); $("#q-help").textContent = "Ctrl and Enter also sends it."; $("#q-help").className = "field-note"; } });
$("#ask-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if ($("#ask-btn").disabled) return;
  const question = $("#q").value.trim();
  if (question.length < 2) {
    $("#q").setAttribute("aria-invalid", "true");
    $("#q-help").textContent = "Type a question first, or choose one of the examples below.";
    $("#q-help").className = "field-note bad";
    return $("#q").focus();
  }
  let over = false;
  const known = new Set((await api("/api/v1/requests").catch(() => [])).map((r) => r.id));
  if ($("#ask-btn").disabled) return;
  setAsking(true);
  $("#answer").replaceChildren();
  delete $("#answer").dataset.id;
  history.replaceState(null, "", "#research");
  follow(async () => (await api("/api/v1/requests")).find((r) => !known.has(r.id) && r.status === "running" && r.query === question)?.id, () => over);
  await busy($("#ask-btn"), "Working", async () => {
    try {
      const r = await post("/api/v1/query", { query: question, orchestration: $("#mode").value, research_strategy: $("#strategy").value, max_model_calls: Number($("#budget").value) });
      over = true;
      $("#live").replaceChildren();
      showAnswer(question, r, r.request_id);
      if (where()[0] === "research") history.replaceState(null, "", `#research/${r.request_id}`);
      else toast("The answer is ready in Research", "good");
    } finally { over = true; setAsking(false); $("#live").replaceChildren(); }
    await loadHistory();
    showPending();
  }, $("#answer"));
});

// ---------------------------------------------------------------- matter file

$("#next").onclick = async () => {
  await busy($("#next"), "Playing", async () => {
    const story = await post(`/api/v1/story/next?policy=${$("#policy").value}`);
    $("#story-out").replaceChildren(...storyResult(story.result || {}));
  }, $("#story-out"));
  await loadMatter().catch(() => {});  // after busy, so the last event leaves the button switched off
  showPending();
};

$("#reset").onclick = async () => {
  if (!await confirmed("Clear this workspace?", "This removes every request, fact and saved action, then restores the starting file. It cannot be undone.", "Clear it")) return;
  await busy($("#reset"), "Clearing", async () => {
    await post("/api/v1/story/reset");
    clearAnswers();
    toast("The workspace was cleared", "good");
    showPending();
  }, $("#reset-out"));
};

const box = $("#doc-dialog"), SEES = { matter_shared: "Everyone on the matter", team_internal: "The legal team", lawyer_private: "Lawyers only" };
$("#add-doc").onclick = () => {
  $("#d-vis").replaceChildren(...me().visibility.map((v) => el("option", { value: v }, SEES[v])));
  $("#doc-error").replaceChildren();
  box.showModal();
  $("#d-id").focus();
};
$("#d-cancel").onclick = () => box.close();
$("#doc-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const id = $("#d-id"), version = $("#d-version"), text = $("#d-text");
  const wrong = [[id, /^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$/, "Give the document a name made of letters, numbers, dots and dashes."], [version, /^[A-Za-z0-9_.-]{1,20}$/, "Give a version such as v1."], [text, /\S/, "Paste the text of the document."]].filter(([field, rule]) => { const bad = !rule.test(field.value.trim()); field.toggleAttribute("aria-invalid", bad); if (bad) field.setAttribute("aria-invalid", "true"); return bad; });
  if (wrong.length) { $("#doc-error").replaceChildren(el("div", { className: "problem", role: "alert" }, wrong.map(([, , words]) => el("div", {}, words)))); return wrong[0][0].focus(); }
  const who = me(), body = { document: { document_id: id.value.trim(), version: version.value.trim(), org: "O1", matter: who.matters[0], visibility: $("#d-vis").value, kind: $("#d-kind").value, text: text.value }, policy: $("#policy").value };
  const added = await busy($("#d-save"), "Adding", async () => {
    const r = await post("/api/v1/matters/ingest-event", body);
    $("#story-out").replaceChildren(reviewView(r));
    toast(r.arrivals[0].duplicate ? "That version was already on file" : "Added to the file", "good");
  }, $("#doc-error"));
  if (!added) return;
  $("#doc-form").reset();
  box.close();
  await loadMatter(body.document.document_id).catch(() => {});
  showPending();
});

// ---------------------------------------------------------------- memory and evaluation

$("#show-old").onchange = () => loadMemory().catch(() => {});
let typing;
$("#fact-search").addEventListener("input", () => { clearTimeout(typing); typing = setTimeout(() => loadMemory().catch(() => {}), 200); });

const runSuite = (suite, button) => busy(button, "Running", async () => {
  $("#eval-out").replaceChildren(...suiteView(await post("/api/v1/eval/run", { suite })).flat(Infinity));
  await loadEvaluation();
}, $("#eval-out"));
$("#run-smoke").onclick = (e) => runSuite("smoke", e.target);
$("#run-verifier").onclick = (e) => runSuite("verifier", e.target);
$("#optimize").onclick = async (e) => {
  await busy(e.target, "Testing", async () => {
    const r = await post("/api/v1/prompts/optimize", { rounds: 1 }), last = r.rounds.at(-1);
    toast(last ? `${title(last.decision)}: ${last.why}` : "No candidate was tested", last?.decision === "promoted" ? "good" : "");
  }, $("#optimize-note"));
  if (!$("#optimize-note").querySelector(".problem")) await loadEvaluation().catch(() => {});
};
$("#rollback").onclick = async (e) => {
  if (!await confirmed("Go back one version?", "The claim checker will use the instruction it was written from. Both versions stay on record.", "Go back")) return;
  await busy(e.target, "Changing", async () => { const r = await post("/api/v1/prompts/claim_verifier/rollback"); toast(`Version ${r.active_version} is in use`, "good"); await loadEvaluation(); }, $("#prompts"));
};
$("#recheck").onclick = (e) => busy(e.target, "Checking", () => PAGES.system(), $("#sys-status").parentElement);

// ---------------------------------------------------------------- start

async function start() {
  try { state.people = await api("/api/v1/actors"); } catch (e) {
    $("#health").textContent = "Server not answering";
    $("#health").className = "health bad";
    $("#main").prepend(el("div", { className: "problem", role: "alert", id: "no-start" }, el("div", {}, e.message), el("button", { type: "button", onclick: () => { $("#no-start").remove(); start(); } }, "Try again")));
    return;
  }
  if (!me()) state.actor = state.people[0].id;
  $("#actor").replaceChildren(...state.people.map((p) => el("option", { value: p.id, selected: p.id === state.actor }, p.name)));
  describePerson().catch(() => {});
  showPending();
  open();
  showHealth().catch(() => {});
}
start();
