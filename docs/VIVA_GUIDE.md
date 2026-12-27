# Viva guide

Twenty-seven likely questions. Questions 21 to 27 are about the claim checker and the Challenge page, so prepare them first. Read each answer, then say it in your own words. If you cannot explain a term, go back to the [learning guide](LEARNING_GUIDE.md). Numbers come from [RESULTS.md](RESULTS.md) and [CLAIM_CHECKER.md](CLAIM_CHECKER.md); look them up before the viva.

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
`select_route()` picks one of two levels: a stronger model for legal research, checking and drafting, and a lighter one for the rest. The experiments in `RESULTS.md` used local Qwen models, 4B and 1.7B. The app now runs on `gemini-3.5-flash-lite` and `gemini-3.1-flash-lite`. Changing model is a setting, not a code change. If one fails, the other is tried. In experiments that switch is off, because it would mix up the results.

**5. When do you run steps in parallel?**
When neither needs the other's output, such as matter facts and legal research. A brief needs the facts, so it waits. With local models on one computer the two must still take turns: when both computed at once, they nearly stopped. With Gemini the calls do overlap, but the free limit on calls per minute holds them back.

## Task 2

**6. How does memory work?**
Working memory is the context for one request. Semantic memory holds facts with source, version and authority. Episodic memory holds lessons. `MemoryStore.write()` rejects a value that is not in its source, and a weak source cannot replace a strong one.

**7. How does it learn from experience?**
When a check finds a failure, `_learn()` saves a strategy, not an answer. `Learner.admit()` refuses one that contains client data. On a later request `recall()` finds it, and it adds a step to the plan. The model itself is not retrained. *Show `test_a_lesson_survives_a_real_process_restart`.*

## Task 3

**8. How is evidence found?**
Keyword and vector search run together, and `ResearchIndex.search()` joins the two rankings. Then `passages()` picks exact sentences. The adversarial strategy also looks for the opposite view.

**9. How do you know a quotation is real?**
The model returns only sentence numbers. Code copies the text and `span_exists()` compares it character by character. That proves the quotation is real, not that it supports the claim, so the claim checker comes after (question 21).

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
The matter facts fit only invoice, payment, certificate and hearing disputes. The claim checker misses left-out conditions. The test labels were written with AI help. There is a stand-in for the query encoder, no real sign-in and a simulated calendar. See [LIMITATIONS.md](LIMITATIONS.md).

**17. Why no agent framework?**
The brief allows one. I wanted every decision to be visible and testable, and the core loop is short. The cost is more code to maintain.

**18. Local models or Gemini?**
The app works with both. Local models cost nothing, keep client data on the computer and give repeatable runs, but they are slower and weaker. I now use Gemini for speed and quality. **The cost is that the text of a request goes to Google.** The matters here are fictional, so that is acceptable for this project. For real clients I would go back to local models, or use a paid service with a data agreement.

**19. How would you scale it?**
A separate model server on a GPU, so that parallel steps really overlap. PostgreSQL, so that several people can write. A job queue for new documents. A calendar that accepts an idempotency key. The access rules would stay the same.

**20. What would you improve first?**
The claim checker's weakness with left-out conditions. Then labels marked by a second person who has not seen the results. Then real sign-in, and matter facts for other kinds of dispute.

## The claim checker and the Challenge page

**21. A quotation is real. How do you know it supports the claim?**
The model must do three things in order: copy the words that decide the claim, name what the claim changed, and only then give a verdict. Code checks that the copied words are in the passage. If they are not, or if a change is named, the claim cannot be "verified". *Show `audit()` and `gate()` in `investigation/verifier.py`.*

**22. Why ask for the words before the verdict?**
A one-word verdict cannot be checked. The words can. The model also has to look at the passage before it decides.

**23. What did that improve?**
On 72 claims not used for tuning, claims sent to a person fell from 16 of 70 to 0 of 72, and right claims accepted went from 33 of 35 to 35 of 35. Wrong claims accepted went from 2 of 35 to 1 of 37. That last change is too small to call an improvement, and I say so.

**24. Can you trust that test?**
Partly. The claims were fixed before the checker changed, and each judgment is wholly in one half. But the AI tool that wrote the checker also wrote the claims and labels. *If you have finished `CLAIM_LABEL_REVIEW.md`, say how many labels you checked and how many you changed. If you have not, say that.*

**25. What is different about your project?**
It attacks its own answers. Under a verified finding, VAIDH makes false versions of the claim, for example without its condition or with another number, and counts how many the checker catches. This is mutation testing, a known method for testing software, applied to legal claims inside the product. *Do not say that nobody has done it. Say that you have not seen it in a tool like this.*

**26. Who makes the false versions? Could the model cheat?**
No model makes them. Fixed rules in `investigation/challenge.py` do, so the same claim always gets the same attacks. The true claim is checked too, because a checker that refuses everything would catch every attack. If the model does not answer, that attack is not counted as caught.

**27. What did the attacks show?**
A real weakness: the checker misses left-out conditions. In the first run only 14 of 118 attacks got an answer before the free daily limit. It caught 11, and missed both left-out conditions and one added reason. A fix is written but switched off until it is measured. *Check `CLAIM_CHECKER.md` for newer numbers before the viva.*

## If you do not know

Say: "I don't know, but this is how I would find out," and open the trace or the test. That is a better answer than a guess.
