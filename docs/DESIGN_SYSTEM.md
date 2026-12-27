# Design system

The page is modelled on a law report. The source's words and the model's words must never look alike.

- **Source words:** serif, on a bronze highlight. Always beside the citation.
- **Model words:** sans serif, inside a dashed box labelled "Drafted by VAIDH. This is analysis, not evidence."

All tokens are CSS custom properties at the top of `src/vaidh/api/static/app.css`.

## Colour

| Token | Value | Use |
|---|---|---|
| paper, sheet, sunk | `#f5f3ec`, `#fffefb`, `#ebe7dc` | Page, raised surface, empty track |
| rule, edge | `#d8d2c3`, `#857f70` | Dividers, control borders |
| ink, soft | `#17212e`, `#545d68` | Text, secondary text |
| navy | `#1b2838` | Masthead, photo ground |
| green | `#1d5a48` | Main action, links, passed |
| bronze, gilt, mark | `#80591a`, `#c9a45c`, `#f3e2b4` | Current page, waiting, source highlight |
| warn, bad | `#7d4f00`, `#9c2a1e` | Status only, always with a shape and words |
| focus | `#1f5fae` | Focus ring |

## Type

| Face | Use |
|---|---|
| STIX Two Text | Headings and quoted sources. Italic for case names |
| Public Sans | Controls, facts, model text |
| IBM Plex Mono | Request IDs, raw step records |

All three are stored locally under the SIL Open Font License.

## Components

| Component | File |
|---|---|
| Status tag, ledger, table, fold, empty state, skeleton, confirm dialog | `ui.js` |
| Answer, outcome line, findings by side, checks, citation copy | `answer.js` |
| Plan graph, agent timeline, step list, live progress | `trace.js` |
| Two accounts, changes, document, alert, decision slip | `records.js` |

## Rules

- A table becomes labelled blocks under 720 px. The navigation becomes a drawer under 1000 px.
- Headings wait for their content on a first visit, so nothing jumps.
- Motion only follows an action. It is off under `prefers-reduced-motion`.
- Photographs appear on Overview, Research and System only. Under 1000 px they carry an even 80% navy shade, because text crosses the bright side.
- If a photograph fails to load, the navy ground keeps the text readable.
