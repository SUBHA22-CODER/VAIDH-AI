# Frontend test report

27 December 2026. Windows 11, Google Chrome driven by Playwright. Screenshots are of the running app: Research, Agent runs and System on Gemini, the rest on offline rules.

## Automated tests

| Part | Result |
|---|---|
| Unit and failure | PASS: 106 passed, 1 skipped (`test_audit_faults.py:254` needs `/proc`, which Windows lacks) |
| Integration | PASS: 128 passed |
| Browser | PASS: 45 passed |

Before the redesign the first two parts gave 233 passed, 1 skipped. The extra test is `test_health.py`.

```bash
pip install -e ".[dev,e2e]"
pytest                # browser tests skip themselves without Playwright
```

CI does not install the `e2e` extra, so the browser tests are skipped there.

## Journey

| Step | Result |
|---|---|
| Open, see matter and model state | PASS |
| Create a matter | BLOCKED: the API has no route |
| Add a document | PASS |
| Ask, and watch recorded steps arrive (Gemini) | PASS: brief in 22.6 s, 9 model calls, 5 findings |
| Investigate a proposition (Gemini) | PASS: 15.2 s, 2 against, 2 conditions. An earlier identical run took 58.8 s |
| Reload during that run | PASS after fix F12 |
| Read plan, timeline and all steps | PASS |
| Play timeline events (Gemini) | PARTIAL: the first was cut short at 20 calls, the second completed |
| Approve once, reject with a note, see the audit | PASS |
| Search and forget a fact | PARTIAL: Forget is tested. Search was not run |
| Quick checks | PASS |
| Test the claim checker | FAIL then, PASS after the rebuild: see below |
| Try one instruction improvement | PASS: the candidate was correctly rejected |
| Go back one instruction version | NOT TESTED in the browser: no version was promoted |
| Restart the server and compare data | PASS: memory, decisions and requests identical |
| Clear the workspace | PARTIAL: the route ran before every browser test. The button was not clicked |
| Command line `query` | PASS |

**Claim checker.** The app's own test did not pass with either setup. On Gemini it showed 8 of 10 claims correct. That figure was not clean: simple rules had answered 4 of the calls after the model hit its daily limit. On offline rules it judged 6 of 10. This measures the checker, not the page, and it was not tuned here. The checker was then rebuilt. The same suite now gives 9 of 10 correct and 0 of 5 wrong claims accepted, all answered by the model. See `CLAIM_CHECKER.md`.

## Negative tests

PASS for all: empty question, incomplete document form, 5,000 characters pasted (kept to the 4,000 limit), same version with other text, markup inside a document, unknown run, unknown document, damaged link, unknown page, server down at start, server lost later, dropped request, HTTP 500, slow reply, model down with and without rules standing in, double click on Ask and Approve, empty workspace, reading outside a person's rights.

NOT TESTED in the browser: an invalid citation, and a workflow that fails for good. The existing backend tests still pass.

## Responsive

PASS. No sideways scroll on any of the 8 pages at 1440, 1366, 768, 390 and 360 px. Five pages were also checked at 320 px.

## Accessibility

- axe: 0 violations across 19 page states at 1440 and 390 px. It cannot judge text over photographs.
- Text over photographs, measured from pixels at six widths: lowest 5.0:1.
- Keyboard: skip link first, the first 14 stops show a focus ring, Escape closes menu and dialogs.
- One `h1` per page and no skipped heading level.
- NOT TESTED: a screen reader, forced colours, 400% zoom. WCAG 2.2 AA is the aim, not a claim.

## Performance

| Page | LCP desktop | LCP slow phone | Layout shift |
|---|---|---|---|
| Overview | 136 ms | 1,656 ms | 0 |
| Research | 428 ms | 2,256 ms | 0 |
| Memory | 428 ms | 2,048 ms | 0 |

Medians of 3 loads from a local server. Slow phone: 4x slower CPU, 1.6 Mbps, 150 ms delay.

- Lighthouse 13.9.1 on Overview: 100 for performance, accessibility, best practices and SEO, on mobile and desktop.
- Moving between pages: 31 to 48 ms to filled content. INP was NOT TESTED, since it needs real users.
- First load: 250 to 430 KB with photographs. Scripts are about 77 KB, not minified.
- Data routes answer in 3 to 5 ms. `/health` takes about 1 s because it contacts the models.

## Console and network

No console errors, script errors or failed requests while capturing the 40 final screenshots.

## Limits

- Chrome only. Firefox, Safari and real phones were NOT TESTED.
- Gemini was driven by hand-run scripts. The test suite uses offline rules.
