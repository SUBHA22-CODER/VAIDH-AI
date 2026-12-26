# Viva guide

Twenty likely questions. Read each answer, then say it in your own words. If you cannot explain a term, go back to the [learning guide](LEARNING_GUIDE.md). Numbers come from [RESULTS.md](RESULTS.md); look them up before the viva.

**Be honest about AI help.** The code was written with an AI assistant, and the README says so. Your job is to show that you understand it, can change it and can judge its results.

## The project

**1. Why did you build this?**
A legal team has long files, and small changes in them matter. An assistant can read quickly, but it must not invent sources, leak another client's file or act without permission. I built one application that covers planning, memory, research, follow-up and evaluation under those limits.

**2. Describe the architecture.**
One engine, one database, one set of access rules. A request is estimated, planned, routed, run and checked. The model proposes and code decides. *Show `docs/ARCHITECTURE.md`, diagram 1, then `Vaidh.handle()` in `orchestrator/engine.py`.*

## Task 1

**3. How does orchestration work?**
`estimate()` reads the wording and lists the capabilities needed. `make_plan()` uses rules when the request is clear and the model when it is not. `validate_plan()` repairs the plan. `_execute()` runs every step whose inputs are ready. If a document arrives during the run, only the steps that read documents run again.

**4. How is a model chosen?**
`select_route()` uses the 4B model for legal research, checking and drafting, and the 1.7B model for lighter work. If one fails, the other is tried. In experiments that switch is off, because it would mix up the results.

**5. When do you run steps in parallel?**
When neither needs the other's output, such as matter facts and legal research. A brief needs the facts, so it waits. On one computer the two models must still take turns: when both computed at once, they nearly stopped. So parallel running helps less here than it would with separate servers.

## Task 2

**6. How does memory work?**
Working memory is the context for one request. Semantic memory holds facts with source, version and authority. Episodic memory holds lessons. `MemoryStore.write()` rejects a value that is not in its source, and a weak source cannot replace a strong one.

**7. How does it learn from experience?**
When a check finds a failure, `_learn()` saves a strategy, not an answer. `Learner.admit()` refuses one that contains client data. On a later request `recall()` finds it, and it adds a step to the plan. The model itself is not retrained. *Show `test_a_lesson_survives_a_real_process_restart`.*

## Task 3

**8. How is evidence found?**
Keyword and vector search run together, and `ResearchIndex.search()` joins the two rankings. Then `passages()` picks exact sentences. The adversarial strategy also looks for the opposite view.

**9. How do you know a quotation is real?**
The model returns only sentence numbers. Code copies the text and `span_exists()` compares it character by character. That proves the quotation is real, not that it supports the claim, so `rule_checks()` and the model's opinion come after. They must agree.

## Task 4

**10. What happens after a crash?**
Each step is saved before the next. `WorkflowRunner.run()` continues from the first unfinished step. The story test kills a real process during a write.

**11. How do you prevent a duplicate action?**
The effect and its receipt are saved in one transaction, under a unique action id. `ActionService.execute()` looks for the receipt before writing. If a reply is lost, we read the ledger and do not repeat the write.

## Task 5

**12. How do you evaluate the system?**
With the supplied checker on 12 common cases, with labelled claims and traces of my own, and with four evaluators compared on the same saved runs. Every metric keeps its counts. VAIDH passed 8 of 12 and the baseline 2. Three failures were only about field names. After I added those names from the checker's messages, VAIDH passed 11, but that is a matching format, not better reasoning. Twelve cases are few, and I had seen their pass results while building, so I call it evidence, not proof.

**13. How does a prompt improve itself?**
`optimize()` shows the model the types of failure and asks for a new instruction. The new one is scored on development and held-out examples. It is promoted only if nothing gets worse, and can be rolled back.

**14. Was your benchmark fair?**
Not at first. My baseline had fewer steps, was not told which documents it could read, and lost a case after one failed call. I marked those results invalid, gave both systems the same conditions and ran everything again. Both numbers are in the results, and only the second is used.

## Judgement

**15. What failed, and how did you fix it?** Pick two, and tell each as *what I saw, what caused it, what I changed*:
- A model server had run out of memory. Rules answered instead, and my script saved them as model results. Now an outage stops an experiment.
- Two models computing at once made each other so slow that calls timed out. Now they take turns.
- A client could upload a fake "court notice" and change the hearing date. Now an outside sender cannot choose the authority of a document.
- My first comparison was unfair to the baseline.
- Memory offered the model at most 12 facts, so the invoice amount could vanish. My own experiment exposed it. Now the token budget decides.

**Which of your ideas did not work?** Structured memory answered no better than recent history, though it kept more facts. Searching for the opposite view found no more adverse evidence than one search. The groundedness gate rejected true claims without stopping any false ones in that test. My hybrid evaluator agreed least with the labels.

**16. What are the limitations?**
Small local models, few test examples labelled by me, a stand-in for the query encoder, no real sign-in and a simulated calendar. See [LIMITATIONS.md](LIMITATIONS.md).

**17. Why no agent framework?**
The brief allows one. I wanted every decision to be visible and testable, and the core loop is short. The cost is more code to maintain.

**18. Why local models?**
No cost, no client data leaves the computer, and fixed versions make runs repeatable. The cost is speed and quality.

**19. How would you scale it?**
A separate model server on a GPU, so that parallel steps really overlap. PostgreSQL, so that several people can write. A job queue for new documents. A calendar that accepts an idempotency key. The access rules would stay the same.

**20. What would you improve first?**
Real sign-in. Then more labelled examples, marked by a second person who has not seen the results. Then the real query encoder.

## If you do not know

Say: "I don't know, but this is how I would find out," and open the trace or the test. That is a better answer than a guess.
