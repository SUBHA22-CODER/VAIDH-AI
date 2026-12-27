# Limitations

## Evaluation

- **The measurements are older than the audit.** The experiments in RESULTS.md were run before the 33 fixes of 26 December. They were not repeated, except for one real-model check in [TEST_COVERAGE.md](TEST_COVERAGE.md).
- **A prompt can be promoted for one better example.** In the real run of 26 December, the score went from 11 to 12 of 12 on the development examples and stayed at 8 of 10 on the others. More examples are needed to tell a real gain from chance.
- **Prompt tests use the small model.** The optimiser scores prompts on the 1.7B model, but the verifier in the application uses the 4B model. A gain on one may not carry over.
- **Small samples.** The common set has 12 cases, and most comparisons use two to four requests. A difference of one or two is not proof.
- **Labels are ours.** The research claims, prompt examples and trace labels were written during this project, not by a lawyer. The trace labels were written after the official pass or fail results had been seen. They are not independent ground truth.
- **One set of models on one computer.** Nothing here shows how a larger model would behave.
- **Temperature 0 makes repeats similar.** Three equal results show stable software, not three independent successes.
- **Fact names.** The supplied guides do not list the exact field names the checker expects. Three cases failed only for that reason. Three names were then added from the checker's messages, which raised VAIDH from 8 to 11 of 12. Treat 8 as the main result. C09 still fails.

## Model, hardware and speed

- Qwen3-1.7B and Qwen3-4B are small. They miss findings, and the 4B model can agree with a claim that is too strong.
- The models share one CPU, so their calls take turns. A full brief takes about two minutes, and parallel steps save little.
- Turn-taking works inside one running program. Two programs that use the models at the same time slow each other, and a call can time out.
- If the models are unavailable, simple rules answer. The answer says so. Rules find much less.

## Research

- The library holds the 230 supplied judgments. "Not found" means not in this library.
- **The bge-m3 query encoder was not available.** The query vector is an average taken from keyword hits, so a question that shares no words with the judgments finds little.
- The saved summaries and roles were made by a model and can be wrong. They help choose passages, and are never quoted as the court's words.
- The rules for words such as "always" and "unless" are for English legal text, and can be wrong in both directions.

## Memory and learning

- `Learner.feedback()` can lower a lesson's confidence and retire it. It is unit-tested, but the application does not call it yet.
- The system learns two kinds of lesson, both written by fixed code. The model is not retrained.
- Source authority levels are set by hand.
- A deleted memory is no longer used, but its words remain in the records of requests that used it before.
- Fact patterns are built for the kinds of document in the supplied matter. Other kinds depend more on the model.

## Reliability and workflow

- The calendar, tasks and outbox are local tables. No real message is sent. "Exactly once" depends on the effect and its receipt sharing one database, so an outside service would need its own idempotency key.
- The adaptive policy can leave a weak signal unread until someone asks about the file.
- One request runs at a time, because there is one database writer. Reading pages is not held up in the same way.
- After several documents near the 200,000-character limit, a short question takes about 0.4 seconds of checking instead of 0.007. Measured in [PERFORMANCE_REPORT.md](PERFORMANCE_REPORT.md).

## Security

There is no real sign-in. See [SECURITY_REVIEW.md](SECURITY_REVIEW.md).

## Future improvements

1. A real sign-in, before anyone uses this on a network.
2. The bge-m3 query encoder, so that a question in new words finds the right judgment.
3. Labels written by a lawyer who has not seen the system's answers.
4. More cases, and a second computer or a GPU, so that differences can be told from chance.
5. A calendar and mail service with idempotency keys in place of the local tables.
6. A checker for the model's reasoning. Today only dates, amounts, sources and permissions are checked.

## Found in the check of 27 December 2026

- **Matter facts fit one kind of dispute.** The topics are invoice, payment, certificate and hearing (`TOPICS` in `src/vaidh/orchestrator/matter_analyst.py`), and some reading rules follow the wording of the supplied story. Another kind of dispute gets fewer facts in its table. Legal research is not limited in this way.
- **A cancelled hearing is raised as missing evidence.** VAIDH does not withdraw the old hearing date by itself.
- **Research can add a finding from a nearby subject.** A question on dying declarations also returned true, correctly quoted findings on accomplice evidence, marked as supporting it. The claim checker tests a claim against its passage, not against the question.
