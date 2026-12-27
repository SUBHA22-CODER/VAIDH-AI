# Evaluator scorecard

**Final score: 89 / 100.** The same assistant built and graded this page, so treat the score as a self-assessment.

The first-pass column was scored after the fixes, from the defects found in the first pass.

| Area | Weight | First pass | Final | Why not full marks |
|---|---|---|---|---|
| Visual design | 15 | 12 | 13 | Photographs show Washington, not an Indian court |
| Ease of use and navigation | 10 | 7 | 9 | Memory is a long page |
| Core functionality | 20 | 16 | 18 | No way to create a matter |
| Agent visibility | 10 | 9 | 9 | Model steps have no time of their own |
| Legal research and evidence | 10 | 6 | 8 | At scoring time the claim checker failed its own test. It has since been rebuilt: see `CLAIM_CHECKER.md` |
| Memory and workflow | 10 | 9 | 9 | Timeline events can stop at 20 model calls |
| Responsive | 10 | 8 | 9 | No real phone was used |
| Accessibility | 5 | 3 | 4 | No screen reader test |
| Performance | 5 | 3 | 5 | |
| Error handling | 5 | 3 | 5 | |
| **Total** | **100** | **76** | **89** | |

## Five biggest weaknesses found, then fixed

1. The page jumped while loading: layout shift 0.94, now 0 (F11).
2. A reload during a run lost sight of it (F12).
3. An investigation did not open with what it found (F13).
4. Tablet text over the photograph had 2.0:1 contrast, now at least 5.8:1 (F16).
5. Headings hid under the masthead, and one error gave advice that could not work (F14, F15).

## Five that remain

1. **The claim checker is not reliable enough.** After the rebuild it accepted 1 of 37 unseen wrong claims, and no person has reviewed the labels yet (`CLAIM_CHECKER.md`). A lawyer must read each passage.
2. **No sign-in.** Anyone who can reach the server can choose any person.
3. **A matter cannot be created** from the page or the API.
4. **Timeline events can stop early** with a real model, at the default 20 calls.
5. **Tested in Chrome only**, with no screen reader and no real phone.
