// Small helpers and wording. Text only: nothing from a document is ever parsed as HTML.
export const $ = (selector) => document.querySelector(selector);

export function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === undefined || value === null) continue;
    if (key in node) node[key] = value;
    else node.setAttribute(key, value);
  }
  node.append(...children.flat(Infinity).filter((c) => c !== null && c !== undefined && c !== false));
  return node;
}

export const plural = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
export const nice = (text) => String(text ?? "").replaceAll("_", " ").replace(/:(?=\S)/g, ": ");
export const title = (text) => nice(text).replace(/^./, (c) => c.toUpperCase());
export const seconds = (ms) => (ms >= 1000 ? `${(ms / 1000).toFixed(1)} s` : `${Math.round(ms || 0)} ms`);

const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
/** Writes 2026-04-23 as 23 April 2026, and keeps a time if there is one. */
export const dates = (text) => String(text ?? "").replace(/\b(\d{4})-(\d\d)-(\d\d)(?:T(\d\d:\d\d)[\d:.+Z]*)?/g, (all, y, m, d, time) => (MONTHS[m - 1] ? `${+d} ${MONTHS[m - 1]} ${y}${time ? `, ${time}` : ""}` : all));

/** matter-a-court-notice:v2 becomes "Court notice, version 2". */
export function source(ref) {
  const [id, version] = String(ref ?? "").split(":");
  return title(id.replace(/^matter-\w-/, "").replaceAll("-", " ")) + (version ? `, version ${version.replace("v", "")}` : "");
}

const FACT = { certificate_voluntariness: "How the certificate was signed", payment_status: "Position on payment", client_update: "Date in the client's message" };
export const factName = (key) => FACT[key] || title(key.replace(/:\d+$/, ""));

/** A moment on this computer's clock, for things that happened here. The matter's own dates keep the time written in the file: use dates(). */
export function when(iso) {
  const t = new Date(iso);
  return Number.isNaN(+t) ? "" : t.toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}
export const flat = (text) => String(text ?? "").replace(/\s+/g, " ").trim();
