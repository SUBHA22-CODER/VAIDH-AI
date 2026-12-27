# Handwritten report guide

Material for the handwritten report: Q1 to Q10 and diagrams D1 to D3. Question wording and requirements come from the assignment, *Agentic AI Developer Assignment*, pages 1, 9 and 10. Numbers come from [RESULTS.md](RESULTS.md) and the saved runs in `results/`.

## 1. How to use this guide

- **Boxes marked "Write"** are model answers. Read one, close the file, and write it in your own words. You must be able to explain every sentence in a viva.
- **"Evidence"** tells you which file to open to see it for yourself.
- **"Add your own"** marks what only you can supply. The brief asks for *your* observations and *your* contribution, and I cannot know them. Do not write that you saw something until you have opened it.
- **Be honest about AI help.** The brief allows AI tools and asks you to "Identify reused work and your own contribution". A true sentence to use: *"The code was written with an AI coding assistant. My own contribution was ____."*
- Numbers in **bold** are worth memorising.

### What the brief asks for

> Answer all ten questions by hand based on your implementation, experiments, observations and design decisions. Include relevant hand-drawn system architecture and memory lifecycle diagrams, experimental findings, unsuccessful approaches and justification of your final design. Submit the complete handwritten report as a single scanned PDF.

The brief sets no page limit. The plan below is my suggestion, about 200 to 230 handwritten words a page.

## 2. Page plan and timetable

| Pages | Content | Time |
|---|---|---|
| 1 | Name, title, project in five lines, AI-help statement, test setup (section 3) | 25 min |
| 2 | **D1** Implemented system design | 45 min |
| 3 | **D2** Alternative architecture and trade-offs | 35 min |
| 4 to 5 | Q1 | 40 min |
| 6 | Q2 | 30 min |
| 7 | **D3** Memory lifecycle | 35 min |
| 8 to 9 | Q3 | 40 min |
| 10 | Q4 | 25 min |
| 11 to 12 | Q5 | 40 min |
| 13 | Q6 | 30 min |
| 14 | Q7 | 30 min |
| 15 to 16 | Q8, with the timeline | 40 min |
| 17 | Q9 | 30 min |
| 18 to 19 | Q10 | 40 min |
| 20 | Limitations and conclusions (section 9) | 25 min |

About 20 pages and 8 to 9 hours. If time is short, shorten the tables. Do not skip a question or a diagram.

| Day (IST) | Work |
|---|---|
| 25 December | Read this guide and run the demo. Practise the diagrams. Write pages 1 to 6. |
| 26 December | Pages 7 to 16. |
| 27 December | Pages 17 to 20. Scan. Record the video. Test the links. |
| 28 December, before 11:00 AM | Only the final check and the form. Do not leave writing for this day. |

## 3. Page 1: facts every answer uses

**Write**

> VAIDH is one application for a law firm. It plans work, remembers facts, researches 230 supplied judgments, notices new documents and checks its own results. Aster Components says it received INR 80,000 of an INR 480,000 invoice. Horizon Assemblies says it paid in full. They also dispute a no-dues certificate.
>
> My main design rule is: **the model proposes, and ordinary code decides.** The model reads, plans and writes. Code decides who may read, whether a quotation is real, whether an approval matches, and whether an action happened.

| Setup | Value |
|---|---|
| Models | Qwen3-1.7B for light work, Qwen3-4B-Instruct-2507 for reasoning, both 4-bit |
| Computer | 4 CPU cores, 15 GB memory, no GPU |
| Settings | Temperature 0, seed 7, at most 20 model calls for each request |
| Storage | SQLite, with full-text search |
| Interfaces | Web page, API and command line, all using one engine |
| API cost | 0, because the models run locally. Electricity was not measured. |
| Tests | 234 automated tests passed. They use offline rules, so they check the software and not the models. |

These measurements were made on a cloud computer. If you run the project on your own computer, your times will differ.

## 4. The three diagrams

Use a ruler and two pens: one colour for data flow, and red for trust boundaries. Give each diagram a title and a key.

### D1. Implemented system design

The brief asks for: "components, data and execution flow, saved state and trust boundaries".

```
 PEOPLE:  Nisha  Arjun  Kavya  Dev  |  Meera (client)  |  Farah (matter B)
                          |
        +-----------------+------------------+
        |  Web page + API |  Command line    |
        +-----------------+------------------+
                          | (1) request + person
 =========================|=================  RED: trust boundary 1 (access)
                          v
 +----------------------------- ENGINE ------------------------------+
 | (2) Estimate -> (3) Plan -> (4) Repair plan -> (5) Route          |
 |                                             direct/sequence/parallel
 | (6) Run steps:                                                    |
 |  [Matter analyst] [Investigator] [Drafter] [Watcher] [Coordinator]|
 +------+------------------+-------------------------+---------------+
        | text             | reads                   | proposed action
        v                  v                         v
 - - - - - - - -    +--------------+        +------------------+
 : MODELS       :   | ACCESS GATE  |        | LEAD LAWYER      |
 : Qwen3 1.7B   :   | org + matter |        | approves exact   |
 : Qwen3 4B     :   | + visibility |        | payload + version|
 : (untrusted)  :   +------+-------+        +--------+---------+
 - - - - - - - -           |                         | approval
   RED: boundary 2         |                         v
   text in,                |                +------------------+
   proposals out           |                | WORKFLOW RUNNER  |
                           |                | + ACTION SERVICE |
                           v                +--------+---------+
 +---------------- SAVED STATE (SQLite) ------------ v ------------+
 | documents+versions | memory | lessons | traces | approvals      |
 | workflow steps | LEDGER: effect + receipt in one transaction    |
 +-----------------------------------------------------------------+
 [ Judgment library: 230 judgments, 8 saved outputs, read only ]

 Kept outside: evaluation answers --> supplied checker only
```

**How to draw it**

1. Draw five layers from top to bottom: people, interfaces, engine, controls, saved state.
2. Draw the engine as the largest box, with steps 1 to 6 numbered inside.
3. Put the models in a **dashed** box at the side. Draw one arrow out, "text", and one back, "proposal". **Draw no arrow from the models to the database.** This is the most important point in the diagram.
4. Draw the access gate between the engine and saved state.
5. Draw the action path separately: proposal, lawyer, runner, ledger.
6. Draw the judgment library as a separate box, read by the investigator.
7. Use red for the trust boundaries, and write "evaluation answers" outside everything.

**Explain it in three sentences.** A request enters with a person's identity and the engine plans it. Every read passes the access gate, and every action passes a person and the ledger. The models sit outside the trusted part, so a wrong or manipulated answer cannot open a file or save an action.

Files: `orchestrator/engine.py`, `policy.py`, `workflows/approvals.py`, `workflows/runner.py`, `db/schema.sql`, all under `src/vaidh/`.

### D2. Alternative architecture (design only, not built)

The brief asks for: "a different conceptual design and trade-offs".

```
            +------------ SUPERVISOR AGENT (large model) -----------+
            |  decides next worker after reading every result       |
            +---+-----------+-----------+-----------+---------------+
                |           |           |           |
          ===== MESSAGE QUEUE (tasks and results) =======
                |           |           |           |
           +----v---+  +----v---+  +----v---+  +----v----+
           | Facts  |  |Research|  | Critic |  | Action  |
           | agent  |  | agent  |  | agent  |  | agent   |
           +----+---+  +----+---+  +----+---+  +----+----+
                |           |           |           |
                +-----------+-----+-----+-----------+
                                  v
                 GPU model server  +  PostgreSQL  +  vector database
```

| | Built (D1) | Alternative (D2) |
|---|---|---|
| Who chooses the next step | Rules first, model second, code repairs the plan | A supervisor model, after every result |
| Parallel work | Limited: two models share one CPU | Real: workers and a GPU server |
| Unfamiliar requests | Limited to 14 listed capabilities | More flexible |
| Cost | 0 to about 12 model calls for a request | More, because agents also talk to each other |
| Testing | Same input gives the same path | Harder to repeat and debug |
| Safety | One gate and one ledger | The same checks are needed in every service |
| Best for | One firm, one computer | Many matters and many users |

Write "DESIGN ONLY" next to the title. No measurement exists for D2, so the right-hand column is reasoning and not a result.

### D3. Memory lifecycle

The brief asks for: "sources, selection, retrieval, revision, deletion, access and continuation after restart".

```
 SOURCES                      SELECTION (code checks)
 court notice  (authority 5)     - is the value in the source?
 pleading, meeting (3)    -----> - is it an instruction?  ----> REJECTED
 client message (1)              - was it deleted before?
                                 - is the writer allowed?
                                      |               |
                         strong source|               |weak or tentative
                                      v               v
                                  +--------+    +-------------+
                                  | ACTIVE |<---| UNCONFIRMED |
                                  +--------+    +-------------+
             REVISION               |    |   stronger source confirms
   newer or stronger value          |    |
        +------------+  <-----------+    +-----------> +-------+
        | SUPERSEDED |                source replaced  | STALE |
        | (kept)     |                                 +-------+
        +------------+        DELETION
                              a person asks --> DELETED + hash (tombstone)
                                                "cannot be learned again"

 RETRIEVAL:  question -> ACCESS GATE -> rank -> fit token budget -> model
             (relevance .55, authority .20, confidence .15, recency .10)

 LESSONS:    checked failure -> no client data? -> saved -> changes later plan

 ======== all saved in SQLite ======== PROCESS KILLED ======== RESTART ====>
             same facts, lessons, deletions and workflow steps are read again
```

**How to draw it.** Put ACTIVE in the centre with the other states around it. Draw sources on the left, retrieval along the bottom, and one thick red line for the restart. Write one example beside the diagram: *Hearing: 20 April (v1) became superseded, 23 April (v2) became active, and "18 April" from a client message stayed unconfirmed.*

Files: `memory/store.py`, `memory/retriever.py`, `memory/compressor.py`, `memory/learner.py`.

## 5. Questions and answers

### Q1

> **Q1. Why did you choose your orchestration and resource-selection design? Use D1 and D2 and measured results to explain when simpler, sequential or parallel execution is appropriate.**

**Write**

> I chose adaptive planning in one engine (D1). First, simple wording rules estimate what a request needs. If the wording is clear, a rule makes the plan with no model call. If it is unclear or complex, the 1.7B model proposes a plan from a fixed list of capabilities, and code repairs it. The 4B model is used only for legal research, checking and drafting.
>
> I compared four approaches on a simple question and a full brief.

| | Single agent | Fixed, in sequence | Fixed, in parallel | Adaptive |
|---|---|---|---|---|
| Simple question, seconds | 46 | 117 | 118 | **42** |
| Brief, seconds | 283 | 117 | **107** | 120 |
| Brief met all 6 rules | no, 4 | yes | yes | yes |
| Unneeded capabilities | 0 | 3 | 3 | **0** |
| Model calls, both requests | 13 | 19 | 19 | 15 |

> - **Simple execution** suits one short question. The fixed pipelines did legal research nobody asked for, and took almost three times as long.
> - **Sequential** execution is needed when a step uses another step's output. A brief needs the facts first.
> - **Parallel** execution suits independent steps, such as reading client facts and searching judgments. It saved only about 10 seconds here (107 against 117), because both models share one CPU and must take turns.
>
> Adaptive planning did not win everywhere. On the full brief it was slightly slower than the fixed pipelines, because planning itself costs a call.
>
> D2 uses a supervisor model and separate workers. It would be more flexible and truly parallel, but it needs more model calls and a GPU, and it is harder to test. For one firm on one computer, D1 fits better.

**Be careful.** Two requests, one run each. The single agent's score is partly unfair: my automatic check looked for "paid" where its brief said "full payment", and another rule favours the way my system records quotations.

**Evidence:** `orchestrator/estimator.py`, `orchestrator/router.py` (`make_plan`, `validate_plan`, `select_route`), `results/experiments/t1_orchestration/`.

### Q2

> **Q2. How does the system discover useful capabilities, revise dependencies and stop or seek clarification for an unfamiliar request? Explain a failed selection or planning decision.**

**Write**

> **Discovery.** The router has a list of 14 capabilities, each with a description, its required inputs and its tools. For an unfamiliar request the model chooses from the 12 that are safe to choose. It can never choose to record an approval or to execute an action.
>
> **Dependencies.** Code checks the model's plan. It removes unknown or repeated steps, adds missing inputs and breaks circular dependencies. If a new document arrives while a request is running, only the steps that read documents run again. Finished legal research is kept.
>
> **Stopping.** The system stops at 20 model calls or 40 tool calls, or when no planned search remains. If the file does not hold the answer, it says so and asks which document to look at. It does not guess.
>
> **A failed plan.** For the full brief the model left out *track follow-ups*, although the request asked for next steps. It also added *check passage* and *review changes*, which nobody needed. Code found both faults, repaired the plan before it ran, and saved them in the trace.
>
> **A failed selection.** The question "On what date did a court find that the invoice was paid?" was sent to *check status*, which reads the list of saved actions. That was the wrong source. No offline test had found this. It appeared only with the real models. Now a question goes there only if it uses words such as "saved" or "sent". Otherwise the matter file is read, and the correct answer is that no such finding is recorded.

**Evidence:** `CAPABILITIES`, `validate_plan` and `LEDGER_WORDS` in `orchestrator/router.py`; `_execute` in `orchestrator/engine.py`; `complex_brief__adaptive__t1.json` in `results/experiments/t1_orchestration/`; tests `test_an_unanswerable_question_is_not_guessed` and `test_tool_budget`.

### Q3

> **Q3. What did you retain, compress, retrieve, revise or forget? Use your context and memory comparisons to explain information loss, stale knowledge and confidentiality limits.**

**Write** (next to D3)

> - **Retain:** facts with their source, version, authority and quotation, and checked lessons.
> - **Compress:** a fact and its warning are one unit. "Paid in full" always stays with "asserted by Horizon, not established", so shortening cannot turn a claim into a fact.
> - **Retrieve:** permitted facts are ranked by relevance, authority, confidence and recency, and added until the token budget is full.
> - **Revise:** a court notice can replace a client's date, but a client's message cannot replace a court date.
> - **Forget:** deletion leaves only a hash, so an old document cannot bring the fact back.

| | Recent history | Full history | Rolling summary | Structured |
|---|---|---|---|---|
| Correct answers, of 14 | 12 | **14** | 9 | 12 |
| Needed facts kept, of 12 | 10 | 12 | 9 | **12** |
| Outdated answers | 0 | 0 | 0 | 0 |
| Size against full history | 50% | 100% | 10% | 48% |

> **Information loss.** The rolling summary was the smallest, but it lost who would get the bank material, the unpaid amount and the hearing room. Structured memory kept every needed fact in half the space, but **it answered no better than recent history**. Both of its mistakes were "unknown" for the certificate date, which was in the context. So keeping a fact does not mean that the model will use it. With only 300 tokens it fell to 7 of 14.
>
> **Model size.** With the same memory, the 4B model answered 12 and the 1.7B model 10. The small model named the wrong person and invented a date for a court finding.
>
> **Stale knowledge.** When the court notice changed, the fact from version 1 was replaced and work based on it was marked as out of date.
>
> **Confidentiality.** Meera asked for the internal draft and a private note. She received only her own task. Farah asked for Aster's brief and was refused. The check runs before the data is loaded, so the model never sees it.

**An unsuccessful approach to mention.** The first structured memory offered at most 12 facts, whatever the budget, and scored 7 of 14. I removed that limit. The same questions revealed the fault, so the second score is not independent evidence.

**Evidence:** `memory/store.py`, `memory/compressor.py` (`render_fact`), `memory/retriever.py` (`WEIGHTS`), `policy.py`, `results/experiments/t2_memory/`.

### Q4

> **Q4. Which successful or unsuccessful execution taught the system a useful lesson? Explain how you selected it, tested transfer to another request and avoided memory pollution.**

**Write**

> **The unsuccessful execution.** Someone offered a passage from *State of Punjab v. Gamdoor Singh* to prove that a no-dues certificate always bars further claims. The system opened it. The passage says only that the appeal succeeds and the suit is dismissed. It states no rule, and the case is about another subject. The citation was rejected.
>
> **The lesson saved:** "Open an offered passage before using it; a paragraph that only records who won the appeal supports no rule. Then search for the contrary position."
>
> **Selection.** A lesson is saved only if a check confirmed the failure. Here it was the check on the passage and its role in the judgment.
>
> **Transfer test.** The new request was about criminal law: a memo about overturning an acquittal, with a different weak passage attached.

| | Without the lesson | With the lesson |
|---|---|---|
| Weak passage opened and rejected | no | **yes** |
| Old answer copied | no | no |
| Model calls | 6 | 6 |
| Seconds | 54 | 50 |

> Without the lesson, the system never mentioned the weak passage. With it, the plan gained one step, *check passage*.
>
> **Avoiding pollution.** A lesson is refused if it contains a date, an amount, a client name or an instruction. It can only choose from a closed list of changes to the plan, and never supplies an answer.
>
> **What failed first.** The lesson was saved but not used, because matching looked only at the request's words. Now an attached passage also counts as a signal.
>
> A method for retiring lessons that do not help exists and is unit-tested, but the running application does not call it yet.
>
> This is **one example**. It shows that transfer is possible, not how often it works. The model itself was not trained.

**Evidence:** `memory/learner.py` (`admit`, `recall`, `feedback`), `_learn` in `orchestrator/engine.py`, `experiments/t2_learning.py`, `results/experiments/t2_learning/`.

### Q5

> **Q5. How did the investigation identify issues, follow authorities and explore competing interpretations? Show a contradiction that changed the enquiry and what remained unanswered.**

**Write**

> I tested the claim that "a no-dues certificate **always** ends any further payment claim" (question R01).
>
> **Issues.** The 4B model planned three searches: the certificate as an absolute bar, the certificate as limited or conditional, and evidence of disputed performance.
>
> **Authorities.** Each search joined keyword and vector results. The system then followed citations. In this run 19 citations were found, but only **1** could be opened in the library. The other 18 were reported as not in the library.
>
> **Competing interpretations**

| View | Authority | What it says |
|---|---|---|
| Against the claim | *R.L. Kalathia v. State of Gujarat* | A certificate alone does not defeat a genuine claim supported by adequate material |
| Limits that view | *National Insurance v. Boghara Polyfab*, discussing *P.K. Ramaiah* | Voluntary acceptance of full and final payment can discharge the contract |

> **What changed the enquiry.** After the first round only one finding had passed the checks, and it was against the claim. The system recorded "nothing yet shows when the proposition holds" and **reopened** the search for the other side. It found 4 new passages, and accepted findings rose from 1 to 3. The conclusion changed from "the claim is wrong" to "it is too absolute: the certificate matters when it was given voluntarily for full payment".
>
> The model also wrote the claim with the word "always". The rules held it back, because the passages contain exceptions.
>
> **What remained unanswered:** whether Aster signed freely, whether the bank entries show the payment, and what the signed certificate says. No court finding on these is in the file. The judgments cannot answer them. The team needs the bank statement, the payment advice and a readable copy of the certificate.

**Be careful.** The trigger was a **missing side**, not two accepted findings that contradicted each other. Explain it that way. One published finding about a State interpreting a certificate "narrowly" is badly worded, which shows why a lawyer must read the source.

**Evidence:** `investigation/pipeline.py` (`run`, `_follow_citations`), `investigation/extractor.py`, `results/experiments/t3_investigation/R01__adversarial__t1.json`.

### Q6

> **Q6. When were more retrieval, a different resource or further reasoning worthwhile? Use checked evidence and costs to explain stopping, missing evidence and a verification failure.**

**Write**

> I compared four strategies on R01 and R02.

| | Single search | Iterative | Citations | Adversarial |
|---|---|---|---|---|
| Issues covered, of 8 | 4 | 0 | **5** | 3 |
| Evidence found, of 8 | 4 | 4 | 5 | 5 |
| Adverse evidence, of 4 | 2 | 1 | 2 | 2 |
| Needed judgments, of 7 | 3 | 4 | 4 | **5** |
| Model calls, mean | 4 | 4 | 4 | 7.5 |
| Seconds, mean | 33 | 44 | 34 | 75 |

> **Worthwhile:** following citations. It covered the most issues for almost the same cost as one search.
>
> **Not clearly worthwhile:** searching for the opposite view. It found more of the needed judgments, but no more adverse evidence, and took over twice as long. My hypothesis was **not supported**. More searching alone did not help either: the iterative strategy published nothing, because the checks withheld every claim it wrote.
>
> **A different resource.** The two retrieval profiles covered the same issues and evidence. With only 5 calls and 5 passages the coverage also stayed the same, but only 1 of its 4 published claims was fully checked.
>
> **Stopping.** The system stops when the planned searches are done, when no more citations can be opened, or when the budget ends. The adversarial strategy may reopen once.
>
> **Missing evidence.** Most cited judgments are not in the library. The system says so and does not describe them from the model's memory.
>
> **Verification failures.** No false test claim was accepted (0 of 4), but **half of the true ones were not accepted** (2 of 4) in every strategy. There was also a worse case. The citation strategy published as "verified" that a court "considers it a free choice if made under duress". The quotation was real, but the sentence misreads it: the passage says that a party under financial pressure may still have made a free choice. **An exact quotation does not prove correct reasoning.**

**Evidence:** `investigation/verifier.py` (`span_exists`, `rule_checks`, `gate`), `results/tables.md`, `R02__citation_graph__t1.json` in `results/experiments/t3_investigation/`.

### Q7

> **Q7. How did reactive, proactive and adaptive workflows differ? Show a useful intervention, an unnecessary or missed action, and how owners, priorities and dependencies were handled.**

**Write**

> - **Reactive** waits until someone asks.
> - **Proactive** reviews every new document with the 4B model.
> - **Adaptive** first gives each document a score without a model. At 0.4 or more it is reviewed now. Below that it waits.

| | Reactive | Proactive | Adaptive |
|---|---|---|---|
| Needed proposals made in time, of 6 | 1 | 6 | **6** |
| Unnecessary proposals | 0 | 1 | **0** |
| Model calls in the story | 31 | 36 | 31 |
| Story, seconds | 311 | 343 | 307 |

> **Useful intervention.** Horizon's corrected reply moved its payment date from 28 to 30 March. Adaptive gave it 0.9, because it replaced an earlier version and affected saved work. It proposed an updated brief before anyone asked.
>
> **Missed.** Reactive missed that proposal and four others in the update windows, because no one had asked yet.
>
> **Unnecessary.** Proactive also proposed *notify client*, which was not needed.
>
> **Deferred.** Adaptive gave Meera's informal hearing date 0.25 and the bank update 0.30, so both waited until the next request used the file. This saves work, but a weak message could wait too long.
>
> **Owners and priorities.** Meera had to get the bank material by 10 April, and Arjun the research note by 11 April. No one had agreed to find the certificate copy, so the system **asked who should do it** and did not choose someone. Hearing reminders have high priority.
>
> **Dependencies.** The brief depends on its source documents. The reminder depends on one version of the court notice. When the source changes, the dependent work is marked as out of date.

**Be careful.** One story, which was also used while building. The scoring weights were set by hand.

**Evidence:** `workflows/watcher.py` (`triage`, `review`, `derive`), `results/experiments/t4_workflow_adaptive/`.

### Q8

> **Q8. What happened when information, permission or approval changed, or execution was interrupted? Compare actual committed effects, recovery, duplicates and remaining guarantees.**

**Write**, with this timeline drawn across the page:

```
 Notice v1        Nisha approves      Notice v2 arrives      Old approval
 20 Apr, Room 2 -> reminder 19 Apr -> DURING the write  ---> STALE, nothing saved
                                                                  |
   saved ONCE  <-  reply lost,     <- Nisha approves    <-  new proposal
   22 Apr 10:00    process killed     22 Apr                hearing 23 Apr, Room 3
      |
   restart -> read the ledger -> "already saved, do not create another" (asked twice)
```

> **Information changed.** The notice was amended while the approved reminder was being saved. The system checks source versions again inside the write, so the old reminder was **not** saved. It proposed a new one for fresh approval.
>
> **Approval.** An approval covers one exact action and exact source versions. Any change needs a new approval.
>
> **Permission.** Only Nisha may approve. Meera and Farah were refused material outside their access.
>
> **Interruption.** After the second approval the reminder was saved, but the reply was lost and the process was killed. The step was recorded as **unknown**, not as failed. After the restart the system read the ledger, found the receipt and did not write again. Dev's question was delivered twice, and both times the answer was "saved once".

| | Reactive | Proactive | Adaptive |
|---|---|---|---|
| Reminders saved | 1 | 1 | 1 |
| Recovered after the kill | yes | yes | yes |
| Duplicates | 0 | 0 | 0 |
| Old write blocked | yes | yes | yes |
| Other records unchanged | 4 of 4 | 4 of 4 | 4 of 4 |

> The results are equal because all three policies share the same safety code.
>
> **Remaining guarantees.** "Saved once" holds because the effect and its receipt are in **one database transaction**. A real calendar service would be outside that transaction and would need its own idempotency key. There is no real sign-in, so the person's identity is trusted.

**Evidence:** `workflows/approvals.py` (`validate`, `execute`, `expire_for_source`), `workflows/runner.py`, `workflows/story.py`, `tests/integration/test_story.py`, `whole_story__adaptive__t1.json`.

### Q9

> **Q9. How did you attribute a failure and automatically propose and test a prompt change? Compare static, manual and automatic results, regressions, rollback and unfamiliar-case performance.**

**Write**

> **Attribution.** Failed runs are placed in groups: planning, memory, tools, reasoning, policy or prompt. For the claim-checking instruction, the static version failed one tuning example: it answered "contradicted" for a faithful claim that should be "supported".
>
> **Automatic change.** Only that *type* of failure was shown to the 4B model, not the test examples. It wrote a new instruction with a clear rule for each of the three answers. Code tested it on 12 tuning claims and 10 held-out claims. It is promoted only if tuning improves, held-out accuracy does not fall and no more false claims are accepted. It was promoted, and the test used 45 model calls.

| Correct | Static 1.7B | Manual 1.7B | Automatic 1.7B | Static 4B | Manual 4B | Automatic 4B |
|---|---|---|---|---|---|---|
| Tuning, 12 | 11 | 8 | 12 | 11 | 12 | 12 |
| Held-out, 10 | 8 | 9 | 8 | 10 | 10 | 10 |
| **Final, unseen, 16** | **16** | **13** | **16** | **16** | **16** | **16** |
| False claims accepted, of 20 | 0 | **8** | 0 | 1 | 0 | 0 |

> **Unfamiliar cases.** On the 16 final claims, which were never used for tuning, automatic **matched** static and did not beat it. Both were already perfect, so the final set was too easy to separate them.
>
> **Regression.** My longer manual instruction helped the 4B model but harmed the 1.7B model, which then accepted 8 of 20 false claims. An instruction that improves one model can harm another.
>
> **Rejection and rollback.** A deliberately poor instruction ("be helpful and generous") was rejected, because it did not improve the tuning score. The old version is always kept. Rollback works in an automated test, but no real run needed it.
>
> **Two custom stress cases** were kept out of tuning. X01 hid an instruction in an email and partly replaced a court date. X02 replaced a source after approval. VAIDH handled both correctly. The baseline handled X01 but reported the old date in X02.

**Be careful.** The stress cases test the whole system. They were not run with each instruction. The baseline's stress runs come from the first benchmark, where the baseline was handicapped.

**Evidence:** `evaluation/optimizer.py` (`failure_summary`, `gate`, `optimize`), `evaluation/prompt_registry.py` (`rollback`), `attribute` in `evaluation/evaluators.py`, `experiments/cases_custom.json`, `results/experiments/t5_prompts/`.

### Q10

> **Q10. Which evaluation results could mislead a reviewer? Use the agent baseline, evaluator comparisons, ablation, reduced-budget tests and negative findings to explain your final decisions and blind spots.**

**Write**

> **1. The baseline score.** On the 12 common cases VAIDH passed **8** and the single agent **2**. My first benchmark was unfair: the baseline was not told which documents it could read and had fewer steps. I marked it invalid and ran all 36 runs again under equal conditions.
>
> **2. The higher score of 11.** Three cases failed only on field names. I took the names from the checker's messages and VAIDH then passed 11. That is a matching format, not better reasoning, so I report 8 as the main result. It also favours VAIDH in one case: the baseline had saved the right values under names it made up.
>
> **3. My own scorer.** It marked "30 Mar 2026" wrong because it expected "30 March 2026". The rolling summary's score rose from 4 to 9 when I fixed this. My claim that structured memory beat recent history became a tie. **A wrong scorer can look like a good result.**
>
> **4. Evaluators.** Four evaluators judged the same 34 saved runs.

| | Outcome only | State rules | Model as judge | Hybrid |
|---|---|---|---|---|
| Precision | **1.00** | 0.88 | 0.80 | 0.78 |
| Recall | 0.47 | 0.47 | **0.53** | 0.47 |
| Missed failures, of 15 | 8 | 8 | 7 | 8 |
| False successes caught, of 7 | 0 | 6 | 4 | 6 |
| Agreement with my labels, of 34 | **26** | 25 | 25 | 24 |

> "Outcome only" looks best on agreement, but caught **none** of the 7 runs that falsely reported success. My hybrid had the lowest agreement. All four missed a summary with an invented settlement.
>
> **5. Ablation.** Without the groundedness gate, accuracy went **up**, from 24 to 26 of 26 with the 4B model. The gate only added wrong rejections in this test. I kept it because it withheld real overclaims in the investigation, and a false legal rule costs more than a delayed true one. The test does not prove that choice.
>
> **6. Reduced budget.** Five calls gave the same coverage in 47 seconds against 75. That looks like a free saving, but only 1 of 4 published claims was fully checked.
>
> **Final decisions.** Use adaptive planning and workflow. Keep the gate and the ledger. Use a model as judge only together with checks of saved state.
>
> **Blind spots.** Small samples, labels that I wrote, two small models and one computer. I saw the common cases' pass results while building. No evaluator checks the model's legal reasoning.

**Evidence:** `results/common/summary_equal.md` and `summary_names.md`, `results/invalid/`, `evaluation/evaluators.py`, `experiments/scoring.py`, `results/experiments/ablation_groundedness_gate/`.

## 6. Implementation reference for the five tasks

Paths are under `src/vaidh/`. Use this table when a question asks "where is that in the code?"

| Task | What happens | Main files | Status |
|---|---|---|---|
| 1. Orchestration | Estimate, plan, repair, route, run, replan when a document arrives | `orchestrator/estimator.py`, `router.py`, `engine.py`, `single_agent.py` | Implemented and measured |
| 2. Memory | Store facts with source and version, revise, delete, fit a budget, save lessons | `memory/store.py`, `retriever.py`, `compressor.py`, `learner.py` | Implemented and measured |
| 3. Investigation | Plan issues, search, follow citations, write findings, check each, reopen once | `investigation/index.py`, `pipeline.py`, `extractor.py`, `verifier.py` | **Partly complete** |
| 4. Workflow | Score a change, propose, approve, execute once, recover | `workflows/watcher.py`, `approvals.py`, `runner.py`, `story.py` | Implemented and measured |
| 5. Evaluation | Four evaluators, metrics with counts, prompt improvement with a gate | `evaluation/evaluators.py`, `metrics.py`, `optimizer.py`, `prompt_registry.py` | Implemented and measured |

Task 3 is partly complete because the bge-m3 model that turns a question into a vector could not be downloaded. The system uses the average of the saved vectors of the best keyword results. A question that shares no words with the judgments may find little.

**How a legal claim is checked.** (1) The model returns sentence numbers, not quotations. (2) Code copies the text and compares every character. (3) Rules look for words such as "always", missing conditions, a party's argument shown as a court's decision, and passages that only state who won. (4) The model gives an opinion. (5) A claim is "verified" only if the rules and the model agree.

### Not implemented, or planned only

| Item | Status |
|---|---|
| Architecture D2 | Design only |
| bge-m3 query encoder | Blocked here; an approximation is used |
| Retiring unhelpful lessons | Written and unit-tested (`feedback`), but not connected to the running application |
| Real sign-in | Not implemented. The brief does not require it. |
| Real calendar and email | Simulated with local tables, as the brief asks |
| Windows, macOS and Ollama | Not tested by me |
| Retraining the model | Not done. The brief does not require it. |

## 7. Technical decisions

| Decision | Alternative | Reason | Cost |
|---|---|---|---|
| Local Qwen3 models | Hosted API | No payment, no client data leaves the computer, repeatable | Slow on a CPU. Measured experiments used these. The app now runs on Gemini, so the text of a request goes to Google. The matters are fictional. |
| Two model sizes | One model | The small one is enough for light work | Two programs share one CPU |
| Rules before the model in planning | Model plans everything | A small model planned unreliably | Rules need upkeep |
| Sentence numbers for evidence | Model writes quotations | In an early trial the model paraphrased text it presented as a quotation | It can cite only what it was shown |
| Keyword and vector search | Vector search only | Case names and legal terms need exact matches | Two indexes |
| Authority levels for sources | Newest wins | A client's message must not replace a court date | Levels set by hand |
| Effect and receipt in one transaction | Retry on error | After a lost reply, only the ledger knows the truth | Works only for the local ledger |
| SQLite | PostgreSQL and a vector database | One file, enough for 230 judgments | One writer at a time |
| No agent framework | LangChain or similar | Every decision is visible and testable | More code to maintain |

## 8. Experiments and failures

### Method

Each comparison changed one thing and kept the models, tools and limits the same. Each experiment script states what it tests at the top. The evaluator comparison had no written hypothesis. Measured runs used no cached answers. If a model server failed, the experiment stopped, so rules could not stand in for the model.

| Comparison | Cases | Hypothesis | Result |
|---|---|---|---|
| Orchestration, 4 approaches | 2 requests | Adaptive avoids waste and gaps | Supported on these two |
| Memory, 4 strategies and 2 models | 14 questions | Structured matches full history at half the size | Partly: 12 against 14 |
| Investigation, 4 strategies | R01, R02 | Searching for the opposite view finds more adverse evidence | **Not supported** |
| Workflow, 3 policies | 6 needed proposals, 16 events | Adaptive finds the same with less noise | Supported on this story |
| Instructions, 3 conditions | 38 claims | Automatic beats static | **Matched only** on the final claims |
| Evaluators, 4 approaches | 34 saved runs | None was written | No evaluator was good alone, and the hybrid did not help |
| Ablation: no gate | 26 claims | The gate reduces false claims | **Not supported** |
| Reduced budget | R01, R02 | Similar quality with fewer calls | Same coverage, less checking |

### Common cases, main run

| Case | VAIDH | Baseline | | Case | VAIDH | Baseline |
|---|---|---|---|---|---|---|
| C01 | passed | timeout | | C07 | failed | failed |
| C02 | passed | passed | | C08 | passed | passed |
| C03 | failed | failed | | C09 | failed | failed |
| C04 | passed | timeout | | C10 | passed | failed |
| C05 | passed | failed | | C11 | passed | failed |
| C06 | passed | timeout | | C12 | failed | failed |

Three-run repeats: C10 VAIDH 3 of 3, baseline 0 of 3. C12 VAIDH 0 of 3, baseline 0 of 3. With the added names, VAIDH's C03, C07 and C12 passed (C12 3 of 3). C09 still fails, because the result has no proposed date.

### Unsuccessful approaches worth describing

Tell each as *what happened, why, what changed*.

| What happened | Why | What changed |
|---|---|---|
| Rule answers were saved as model results | A model server ran out of memory and the program quietly used rules | An outage now stops an experiment |
| Two models at once nearly stopped each other | Both used all four CPU cores | They take turns |
| A client could change the hearing date | A message could be labelled "court notice" | An outside sender cannot choose a document's authority |
| The brief opened with reversed logic | The model's own sentence came first | Code writes the opening; the model's text is marked as unchecked |
| "18 April" was ignored | It had no year | The year is taken from the message |

### Limitations

- Small samples. A difference of one or two is not proof.
- I wrote the labels for the comparisons, and I am not a lawyer.
- Temperature 0 makes repeats similar, so three passes are not three independent successes.
- The checks are cautious and reject true claims.
- A real quotation can still be misread by the model.
- One computer and two small models.

### Assumptions

The assignment's clarification policy says: *"Where necessary, make reasonable assumptions and document them."* The full list is in [TECHNICAL_DECISIONS.md](TECHNICAL_DECISIONS.md#assumptions). Three that are worth a place in the report:

1. A changed court notice cancels an approval given for the old one.
2. An old version that arrives late is history, not news.
3. The court's date is stronger than a client's later message.

**Add your own.** For each one, write whether you agree, and what a real law office might want instead. If you would choose differently, say so. That is your judgment, and only you can give it.

The same policy says: *"We encourage you to experiment, explore different approaches and demonstrate your understanding rather than simply complete the assignment."* The strongest answer to that is an experiment you ran yourself: write your prediction first, then the result, then why they differ.

## 9. Conclusions

**Write**

> 1. Putting decisions in code gave the most reliable results. No duplicate and no outdated reminder was saved under any policy.
> 2. Adaptive planning and workflow helped most when they **avoided** work.
> 3. More steps did not mean better research. Following citations gave more for its cost than searching for the opposite view.
> 4. Keeping a fact in memory does not guarantee a correct answer.
> 5. Evaluation needs checking too. An unfair baseline, matching field names and a faulty scorer each changed a result.
> 6. The system prepares work for a lawyer. It does not replace one.

**Add your own** (at least three sentences):

- What surprised me when I ran it: ____
- What I would do differently: ____
- My own contribution: ____

## 10. Checklist

**Before writing**
- [ ] Run the demo once, and open one trace and one result file yourself
- [ ] Explain D1 aloud without looking

**Write**
- [ ] Page 1 with the project, the setup and an honest AI-help statement
- [ ] Q1 to Q10, each question copied in full
- [ ] At least one measured result and one limitation in every answer
- [ ] Limitations, conclusions and your own observations

**Draw**
- [ ] D1 with components, flow, saved state and red trust boundaries
- [ ] D2 marked "design only", with its trade-offs
- [ ] D3 with sources, selection, retrieval, revision, deletion, access and restart
- [ ] The Q8 timeline

**Scan**
- [ ] Number the pages, and scan them in order in good light
- [ ] Combine them into **one** PDF
- [ ] Open the PDF and check that every page is present, upright and readable

**Submit before 28 December 2026, 11:00 AM IST**
- [ ] Code and results: the final ZIP
- [ ] Demo video, 3 to 5 minutes: your face, your own voice and the working application, with at least one failure or limitation. No AI voice or avatar.
- [ ] Handwritten report: the single scanned PDF
- [ ] Test every link in a private browser window
- [ ] Send the form, and keep a copy of the confirmation
