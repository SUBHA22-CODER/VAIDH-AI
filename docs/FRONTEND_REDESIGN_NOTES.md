# Frontend redesign notes

27 December 2026. Before and after: [screenshots/before](screenshots/before), [screenshots/after](screenshots/after).

## Skills used

| Skill | What it changed |
|---|---|
| `frontend-design` | The law report concept, typefaces, top masthead in place of a sidebar |
| `redesign-existing-projects` | Kept the plain HTML, CSS and JavaScript stack |
| `dataviz` | Plan graph, timeline, metric bars with counts beside them |
| `ecc:accessibility` | Focus, labels, target size, dialogs |
| `ecc:e2e-testing` | Browser suite waits for conditions, with few fixed delays |

Figma: BLOCKED. The integration is installed but not signed in, so it was not used.

## Pages

| Page | Was | Now |
|---|---|---|
| Overview | None | What needs attention, what changed, recent runs |
| Matter file | Matter file | Adds a document form and the two accounts side by side |
| Research | Ask | Live progress, findings by side, exact passage beside each claim |
| Agent runs | A fold inside an answer | Plan graph, timeline and every recorded step |
| Decisions | Decide | Adds a note for the record and an audit trail |
| Memory | Memory | Separates facts from lessons. Adds search and Forget |
| Evaluation | Quality | Adds past runs and going back one instruction version |
| System | None | Model health, people and rights, clear workspace |

Old links (`#ask`, `#file`, `#decide`, `#quality`) still open.

## What stayed the same

- No API route, request or response shape changed. Storage and the command line were not changed.
- One backend function changed: `LLMClient.health()` now asks both model servers together (BUG-F08).
- Every number on screen comes from the API. Live progress reads the recorded trace.

## Photographs

Three, by Carol M. Highsmith, Library of Congress, listed as public domain on Wikimedia Commons. Links are in [`images/CREDITS.md`](../src/vaidh/api/static/images/CREDITS.md). They show Washington, not an Indian court.

## Not available

- Creating a matter. The API has no route for it, so the page has no button for it.
