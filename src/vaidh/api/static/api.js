// The server, the person in use, and running one action at a time.
import { $, el } from "./dom.js";

export const state = { people: [], actor: localStorage.getItem("actor") || "arjun" };
export const me = () => state.people.find((p) => p.id === state.actor);
export const personName = (id) => state.people.find((p) => p.id === id)?.name || id;
let running = 0;

export class PersonChanged extends Error {}

export async function api(path, options = {}) {
  const asked = state.actor;
  const reply = await fetch(path, {
    ...options,
    headers: { "Content-Type": "application/json", "X-Actor": asked },
    body: options.body ? JSON.stringify(options.body) : undefined,
  }).catch(() => { throw new Error("VAIDH did not answer. Check that its window is still open, then try again."); });
  const data = await reply.json().catch(() => ({}));
  if (asked !== state.actor) throw new PersonChanged();  // one person's records must never appear on another person's screen
  if (!reply.ok) throw new Error(typeof data.detail === "string" ? data.detail : `The server returned ${reply.status}. Check the window where VAIDH is running.`);
  return data;
}
export const post = (path, body) => api(path, { method: "POST", body });

export function toast(message, tone = "") {
  const note = el("div", { className: `toast ${tone}` }, message);
  $("#toasts").append(note);
  setTimeout(() => note.remove(), 6000);
}

/** Runs one action, counts the seconds on its button and shows an error next to it. Nobody can switch person until it ends. */
export async function busy(button, label, action, errorPlace) {
  const words = button.textContent, start = Date.now();
  button.disabled = true;
  running += 1;
  $("#actor").disabled = true;
  button.textContent = label;
  const clock = setInterval(() => { button.textContent = `${label}, ${Math.round((Date.now() - start) / 1000)} s`; }, 1000);
  try {
    errorPlace.querySelector(":scope > .problem")?.remove();
    await action();
    return true;
  } catch (error) {
    if (!(error instanceof PersonChanged)) errorPlace.prepend(el("div", { className: "problem", role: "alert" }, error.message));
    return false;
  } finally {
    clearInterval(clock);
    running -= 1;
    $("#actor").disabled = running > 0;
    button.disabled = false;
    button.textContent = words;
  }
}
