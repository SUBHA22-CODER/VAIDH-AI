# Demonstration script, about 4 minutes

**You must show your own face, use your own voice and record your own screen.** AI voices and avatars are not allowed. The "say" column gives points, not lines to read.

## Before you record

1. Start `vaidh serve`. Check that the top right says "Models ready", then ask one short question. After a restart the page learns that Gemini's daily limit is used up only when a question is refused.
2. **Matter file**: choose *Start over*, then play the first five events. This takes several minutes, so do it early.
3. Ask the brief question once, so that you know how long it takes. Record the waiting time only if you want to cut it later, and say that you cut it.
4. Gemini's free limit was 500 requests a day for each model on 27 December 2026. One brief took 9 to 16. Do not run the experiments on the same day before you record.
5. Open `docs/RESULTS.md` and `docs/ARCHITECTURE.md` in other tabs.
6. Practise once with a timer.

## Sequence

| Time | Show | Say |
|---|---|---|
| 0:00 | Your face | Your name. Legal files are long, and a wrong or invented source is dangerous. One rule: the model proposes, code decides. |
| 0:20 | **Research**, as Arjun: *What are the parties' positions on the payment, and which judgments discuss no-dues certificates?* Then open *See how it ran*. | The request has two parts that do not need each other, so they run in parallel. The plan, the tools and the model are all visible. |
| 0:55 | The claims under the answer | Each claim is tied to exact characters in a judgment. The model gave sentence numbers and code copied the words. Open the checks and point at the deciding words. |
| 1:15 | **Attack this claim** under one finding, or the **Challenge** page | VAIDH makes false versions of its own claim and counts what it catches. If one gets through, show it: that is the point of the test. |
| 1:35 | **Memory** | A fact has a source and a version. Show one that was replaced. Show a lesson, and say that it changes the next plan and does not retrain the model. Switch to Farah: she sees none of this matter. |
| 2:10 | **Matter file**, play the next event. Then **Decisions**, as Nisha. | The notice changed while the reminder was being saved. The old approval no longer fits, so nothing was saved and a new proposal is waiting. |
| 2:35 | Play the lost reply and the restart | The reply was lost and the process was killed. The ledger shows one saved action, not two. |
| 2:50 | **Evaluation**, then `RESULTS.md` | Four ways to judge a run, and how a new instruction is tested before it is used. Read out one result that helped and **one that did not**. |
| 3:30 | Diagram 1 in `ARCHITECTURE.md`, then your face | My first comparison was unfair, so I marked it invalid and repeated it. The main limits. What you did yourself, how you used AI, and what you learned. |

## If something fails while recording

- `python scripts/run_demo.py` shows the same path in the terminal.
- If you use `--fast`, **say that no model is running**.
- Never present an old result as a live one.

Prepare with [VIVA_GUIDE.md](VIVA_GUIDE.md).
