// Parts used on more than one page.
import { $, el, flat, title } from "./dom.js";

export const STATUS = {
  success: ["Done", "good"], needs_approval: ["Needs approval", "warn"], needs_check: ["Saved state must be checked", "warn"],
  abstained: ["Not enough evidence", "warn"], refused: ["Refused", "bad"], failed: ["Failed", "bad"], interrupted: ["Interrupted", "bad"], running: ["Running", ""],
};
/** A request that never finished says "running" for ever. After ten minutes it was interrupted. */
export const liveStatus = (r) => (r.status === "running" && Date.now() - new Date(r.created_at) > 600000 ? "interrupted" : r.status);
export const statusTag = (key) => { const [words, tone] = STATUS[key] || [title(key), ""]; return el("span", { className: `status ${tone}` }, words); };
export const statusWords = (key) => (STATUS[key] || [title(key)])[0];
export const tag = (words, tone = "") => el("span", { className: `status ${tone}` }, words);
export const empty = (...content) => el("p", { className: "empty" }, content);
export const skeleton = (lines = 4) => el("div", { className: "skeleton", "aria-label": "Loading", role: "img" }, Array.from({ length: lines }, () => el("i")));
export const fold = (summary, ...content) => el("details", { className: "fold" }, el("summary", {}, summary), content);
export const quote = (text, fresh = false) => el("mark", { className: fresh ? "sweep" : "" }, flat(text));
export const caseName = (name) => el("span", { className: "casename" }, name);
/** Rows of [term, value, note]. */
export const ledger = (rows) => rows.filter(Boolean).map(([term, value, note]) => el("div", {}, el("dt", {}, term), el("dd", {}, value), note ? el("dd", { className: "note" }, note) : null));

/** Columns are {label, num, full, cell}. On a phone each row becomes a labelled block. */
export function table(caption, columns, rows) {
  return el("div", { className: "scroll" }, el("table", { className: "table stack" }, el("caption", { className: "sr" }, caption),
    el("thead", {}, el("tr", {}, columns.map((c) => el("th", { scope: "col", className: c.num ? "num" : "" }, c.label)))),
    el("tbody", {}, rows.map((r) => el("tr", {}, columns.map((c) => el("td", { className: `${c.num ? "num" : ""} ${c.full ? "full" : ""}`, "data-label": c.full ? null : c.label }, c.cell(r))))))));
}

export function shortened(text, length = 90) { const t = flat(text); return t.length > length ? `${t.slice(0, length - 2).trimEnd()}…` : t; }

/** Asks before something that cannot be undone. Escape and Cancel both mean no. */
export function confirmed(heading, text, yes) {
  const box = $("#confirm");
  $("#confirm-title").textContent = heading;
  $("#confirm-text").textContent = text;
  $("#confirm-yes").textContent = yes;
  box.returnValue = "";
  box.showModal();
  return new Promise((done) => box.addEventListener("close", () => done(box.returnValue === "yes"), { once: true }));
}

export const share = (m) => (m.value == null ? "Not measured" : m.denominator ? `${m.numerator} of ${m.denominator}` : m.value <= 1 ? `${Math.round(m.value * 100)}%` : String(m.value));
export const metricRow = (m) => el("div", { className: "metric" }, el("span", {}, title(m.name)), el("div", { className: "lane", "aria-hidden": "true" }, m.value != null && m.value <= 1 ? el("i", { style: `left:0;width:${m.value * 100}%` }) : null), el("b", {}, share(m)));
