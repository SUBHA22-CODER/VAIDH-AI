# The claim checker: what changed and what it measures

Measured on 27 December 2026 with `gemini-3.5-flash-lite`. Raw rows are in `results/claim_checker/`.

## Result on 72 unseen claims

| | Old checker | New checker |
|---|---|---|
| Wrong claims accepted | 2 of 35 (2 more unmeasured) | 1 of 37 |
| Right claims accepted | 33 of 35 | 35 of 35 |
| Sent to a person | 16 of 70 | 0 of 72 |

The clear gain is that claims no longer end up "uncertain". The drop in wrong claims accepted, from 2 to 1, is too small to call a real difference. With 1 of 37, the true rate could be anywhere from about 0.5% to 14% (95% Wilson interval).

On the 36 development claims, used to tune the checker, the new version accepted 0 of 18 wrong claims and all 18 right ones. The app's older set of 10 claims now gives 9 correct, 0 of 5 wrong claims accepted, and every claim answered by the model.

## The one it missed

- Passage (`bench_test-31`): no reasoned order is needed where the provisions involve only arithmetic or simple verification.
- Claim: "The authority need not give reasons for its orders."
- The checker accepted it. It pointed at the right words and did not notice that the condition was gone. It was not tuned to fix this, because that would spoil the test.

## How it works now

1. The model must copy the exact words of the passage that decide the claim.
2. It must name what the claim changed, from a fixed list: dropped condition, wider scope, wrong speaker, changed detail, added fact, reversed meaning, different subject, or none.
3. Only then does it give a verdict.
4. Code checks that the copied words are in the passage. If they are not, the claim cannot be "verified".
5. If the model names a change but still says "supported", the claim cannot be "verified".
6. If the model does not answer and simple rules stand in, the claim cannot be "verified". The app's own claim test then reports the gap and does not pass.

The page shows the deciding words under each claim.

## How the test was kept fair

- 108 claims over 53 judgments. None of these judgments is in the older claim sets.
- The claims were fixed before the checker was changed. SHA-256: `e60e90ae9abfb087c91e067201833330f6c185b49415e7b37267aac55177eb23`.
- Each judgment is wholly in development or wholly in the unseen test.
- The new checker was run on the unseen claims once, after its code was frozen.
- Simple rules never stood in for the model in these runs.

## What weakens this result

- Claude Code wrote the claims, the labels and the checker. **No person has reviewed the labels.** Use `CLAIM_LABEL_REVIEW.md`.
- The author of the checker had written the unseen claims, so they were unseen by the tuning, not by the author. One word rule, for a party's argument told as fact, was written with that knowledge. It decided none of the 72 outcomes.
- Each claim has one short passage. Real claims can rest on several.
- One model, one run. Results for `gemini-3.1-flash-lite` are NOT VERIFIED: the free tier limited the runs.
- The prompt results in `RESULTS.md` (T5) used the old wording and other models. They do not describe this checker.

## Run it again

```
python experiments/t6_claim_checker.py --split all --model gemini-3.5-flash-lite --tag mine
```

It takes about six minutes on a free key.

## VAIDH attacks its own claims

The Challenge page and the "Attack this claim" button make false versions of a true claim: condition left out, scope widened, meaning reversed, number changed, wrong speaker, reason added. Fixed rules in `src/vaidh/investigation/challenge.py` make them, so no model chooses how it is tested. The true claim is checked too, because a checker that refuses everything would catch every attack.

This is mutation testing, a known method from software testing, applied to legal claims inside the product.

**First result, incomplete.** Of 118 attacks, 14 got an answer before the daily limit of the free key was reached. The checker caught 11. It missed both claims with a condition left out and one with an added reason. The other 104 are NOT VERIFIED. Rows: `results/claim_checker/attack-before-partial-gemini-3.5-flash-lite-all.json`.

**A fix is written and switched off.** With `VAIDH_CHECK_CONDITIONS=1` the checker asks a second question about left-out conditions. Its effect on a real model is NOT VERIFIED. To measure it:

```
python experiments/t6_claim_checker.py --attack --split all --model gemini-3.5-flash-lite --tag attack-before
python experiments/t6_claim_checker.py --attack --conditions --split all --model gemini-3.5-flash-lite --tag attack-after
python experiments/t6_claim_checker.py --conditions --split all --model gemini-3.5-flash-lite --tag conditions
```

The last run matters as much as the second: the new question must not reject right claims.
