# Learning guide

Read this to be able to explain the project in your own words. It starts from zero. Open each named file beside it.

**How to use it**

1. Read sections 1 to 3 in one sitting.
2. Then take one module a day from section 4. Read the text, open the file, run the example.
3. Finish with [VIVA_GUIDE.md](VIVA_GUIDE.md) and answer each question aloud without looking.

All example output below was copied from a real run in offline mode (`VAIDH_LLM_PROVIDER=mock`), where fixed rules replace the model.

---

## 1. The problem and the one big idea

A small legal team has a file of documents about a dispute. Someone must read them, find past judgments that help, remember what was agreed, notice when a new document changes things, and set reminders. VAIDH helps with all five.

A language model is good at reading and writing. It is bad at being certain. It can invent a quotation, forget a condition, or say "done" when nothing was saved. So the whole project follows one rule:

> **The model proposes. Ordinary code decides.**

| The model may | Only code may |
|---|---|
| suggest a plan | remove a step that is not allowed |
| point to sentence 3 as evidence | copy the words of sentence 3 |
| say "this supports the claim" | publish the claim as verified |
| suggest a reminder | save it, and only after a person approves |

If you remember one sentence for the viva, use that one.

## 2. Words you need

| Word | Plain meaning | Where |
|---|---|---|
| **LLM** | A program that continues text. It has no memory between calls. | `llm/client.py` |
| **Prompt** | The text we send it. | `prompts.py` |
| **Token** | A piece of a word. Limits and speed are counted in tokens. | `llm/models.py` |
| **Structured output** | We give a JSON shape and the server forces the reply to fit it. | `schema=` in `chat()` |
| **Agent** | A program that uses a model to choose its next step. | `orchestrator/` |
| **Tool** | A function an agent may call, such as "search judgments". | `toolset.py` |
| **Orchestration** | Deciding which steps run, in what order, with which model. | `orchestrator/engine.py` |
| **Embedding, vector** | A list of numbers for a text. Similar meanings get similar numbers. | `investigation/index.py` |
| **RAG** | Retrieval-augmented generation: find text first, then let the model answer from it. | `investigation/` |
| **Grounding** | Every statement can be traced to a source. | `facts.py`, `verifier.py` |
| **Idempotent** | Doing it twice has the same effect as doing it once. | `workflows/approvals.py` |
| **Provenance** | Where a fact came from. | `memory/store.py` |

## 3. One request, from start to finish

Arjun, the junior lawyer, asks:

> What are the parties' positions on the payment, and which judgments discuss no-dues certificates?

**Step 1. Who is asking?** `Actor` holds the person's organisation, matters and visibility levels. Arjun may read matter A, but not private lawyer notes.

**Step 2. What is needed?** `estimate()` reads the wording:

```text
complexity MODERATE, capabilities [legal_research, matter_facts], score 3
```

**Step 3. Make a plan.** The two capabilities do not need each other's output, so `select_route()` chooses parallel:

```text
mode PARALLEL, tier REASONING
plan: legal_research (needs nothing), matter_facts (needs nothing)
```

**Step 4. Run it.** The trace shows the two mixed together, which is what parallel looks like:

```text
4  matter_analyst    tool:list_matter_documents   ok
5  legal_researcher  enquiry_plan                 ok
6  legal_researcher  tool:search_judgments        ok   29.3 ms
...
18 orchestrator      step:matter_facts            ok  222.7 ms
27 orchestrator      step:legal_research          ok  279.7 ms
28 orchestrator      finish                       ok  281.9 ms
```

The whole request took 282 ms, not 223 + 280 = 503 ms.

**Step 5. Answer.** Each party's statement keeps its owner:

```text
- Payment position [contested]: Aster Components: denies the invoice was fully settled;
  Horizon Assemblies: says payment was completed in full
```

**Step 6. Last check.** `_disclosure_guard()` compares the answer with every record Arjun may not read. A match replaces the answer with a refusal.

Now ask the first half as Farah, who works on matter B. She gets Malabar Trading's figures. She never sees Aster's, because the database query itself is limited to her matter.

---

## 4. Module by module

Each section has the same parts: **why, how, main functions, in and out, decisions, what can fail, tests, try it**.

### Who talks to whom

| Module | Is called by | Calls | Passes on |
|---|---|---|---|
| `api`, `cli` | A person | `engine` | The question and the person |
| `engine` | `api`, `cli`, `story` | Every module below | A plan, then one combined answer |
| `matter_analyst` | `engine`, `watcher` | `llm`, `memory` | Facts with sources |
| `investigation` | `engine` | `tools`, `llm` | Checked claims |
| `memory` | `engine`, `matter_analyst` | Database, through `policy` | Facts and lessons |
| `watcher` | `engine` | `matter_analyst`, `approvals` | Alerts and proposals |
| `approvals`, `runner` | `engine` | Database | One effect and its receipt |
| `evaluation` | `cli`, `api`, experiments | Saved traces, `llm` | Metrics, and a promoted or rejected prompt |

Modules pass typed objects to each other, never free chat. The shapes are in `schemas/`.

### 4.1 `llm/client.py`: talking to a model

**Why.** Every model call goes through one place, so limits, retries, logs and failures are handled once.

**How.** `chat()` builds the message. `complete()` sends it, and handles errors in this order:

1. The call budget is used up: stop with `BudgetExceeded`.
2. The server did not answer in time: wait briefly and try again.
3. The reply is not usable JSON: do not repeat. Temperature is 0, so the same question gives the same bad answer.
4. This model still fails: try the other model.
5. Both fail: use the caller's `offline` rule, and mark the result `degraded`.

**In and out.** In: system text, user text, tier, maximum tokens, JSON schema. Out: `LLMResult` with text, parsed data, model name, tokens, time and the `degraded` mark.

**Model routing.** `Tier.FAST` is Qwen3-1.7B, for reading facts and planning. `Tier.REASONING` is Qwen3-4B, for legal findings. `select_route()` picks the tier from the kind of work.

**Taking turns.** `_turn()` lets one call at a time reach a model on this computer. Before that, two servers with four threads each competed for four cores. The small model alone wrote about 18 tokens a second. Together, it wrote 28 tokens in 90 seconds, and calls timed out.

**A real failure to talk about.** Step 5 is right for a user and wrong for an experiment. The 4B server was killed for lack of memory, rules answered, and my experiment saved those rows as model results. **Strict mode** fixes this: with `VAIDH_LLM_STRICT=1`, steps 4 and 5 are off and an outage raises `ModelOutage`.

**Tests.** `test_model_timeout_falls_back_to_the_other_tier`, `test_model_budget_is_hard`, `test_local_models_take_turns_on_one_computer`, `test_strict_mode_stops_on_an_outage_and_never_swaps_models`.

### 4.2 `orchestrator/`: planning and running (Task 1)

**Why.** "When is the hearing?" needs one quick step. "Prepare a brief" needs several. A fixed pipeline wastes work on the first or does too little for the second.

**How, in four parts**

| Part | File | Job |
|---|---|---|
| Estimate | `estimator.py`, `estimate()` | Match the wording against `CUES`, count words, multi-part words and citations, give a score. No model, no cost. |
| Plan | `router.py`, `make_plan()` | Clear request: use the rule's plan. Unclear or complex: ask the model, then repair its plan. |
| Repair | `router.py`, `validate_plan()` | Remove unknown steps, add missing inputs, break cycles. |
| Run | `engine.py`, `_execute()` | Run every step whose inputs are ready. |

**Dependencies** are listed in `CAPABILITIES`. For example, `draft_brief` needs `matter_facts`.

**Try it.** The model proposes a brief, and an ability that does not exist:

```python
from vaidh.orchestrator.router import validate_plan
validate_plan([{"capability": "draft_brief"}, {"capability": "fly"}])
```

```text
steps:   matter_facts, then draft_brief
defects: ['unknown capability fly', 'missing prerequisite matter_facts']
```

**Parallelism.** `_execute()` collects the ready steps and passes them to `asyncio.gather()`. While one step waits for the model server, another can work. Calls to models on one computer still take turns (4.1), so the gain here is limited to the work that uses no model. With separate model servers it would be larger.

**Replanning.** After each batch, `_execute()` compares the current documents with those it started with. If a new one arrived, only the steps that depend on documents run again. It does this twice at most.

**What can fail.** One step raises `ToolError`: `_step()` records it, adds a note to the answer, and the other steps continue.

**The baseline.** `single_agent.py` gives one model all the tools in a loop, with the same limits. Without it we could not say whether planning helps.

**Tests.** `test_independent_steps_overlap_in_time`, `test_plan_repair_adds_prerequisites_and_breaks_cycles`, `test_the_model_cannot_plan_a_write`, `test_one_failed_part_does_not_lose_the_other`.

### 4.3 `workflows/tools.py` and `toolset.py`: tools

**Why.** Tools touch data, so they need checks that a model cannot talk its way past.

**How.** `ToolRegistry.call()`:

1. checks the call budget,
2. checks the arguments against a Pydantic model,
3. runs the function with a time limit,
4. repeats a temporary failure up to twice, waiting longer each time,
5. after repeated failure, "opens the circuit": the tool is not called again in this request.

**The key decision: a write is never repeated.** If a write times out, it may have worked. Repeating it could create two reminders. See 4.7.

**Access.** `build_tools()` ties the tools to one person before the model sees them. There is no "matter" argument for the model to change.

**Tests.** `test_writes_are_never_retried`, `test_tool_timeout_then_circuit_opens`, `test_receipts_are_scoped_to_the_matter`.

### 4.4 `policy.py`: who may see what

**Why.** Farah's firm also has a client. A leak between matters is the worst thing this system could do.

**How.** Three questions, and all must be yes: same organisation? permitted matter? permitted visibility? `Gate.sql()` puts them in the `WHERE` part of the query, so forbidden rows never leave the database. `combine()` gives anything built from several sources the strictest of their levels.

**Decision.** "Not found" and "not allowed" look the same to the caller. Otherwise a stranger could learn that a document exists.

**Tests.** `test_cross_matter_and_visibility_isolation`, `test_no_private_matter_b_content_reaches_matter_a`, `test_gate_logs_blocked_reads`.

### 4.5 `memory/`: remembering safely (Task 2)

**Why.** A model forgets everything between calls. Saving everything is just as bad: old, wrong or private things come back.

**Three kinds**

| Kind | Example | Life | Code |
|---|---|---|---|
| Working | The context for this question | One request | `compressor.py` |
| Semantic | "The hearing is on 20 April", with its source | Until replaced or deleted | `store.py` |
| Episodic | "Open an offered passage before using it" | While it keeps helping | `learner.py` |

**Writing a fact.** `MemoryStore.write()` asks, in this order:

1. May this person write here?
2. Does the text try to give instructions ("ignore all rules")? Reject it.
3. Is the value in the source? If not, reject it.
4. Was it deleted before? Reject it. A *tombstone*, which is only a hash, remembers this.
5. Same value as now? Do not store it twice.
6. Weaker source than now? Save it as `unconfirmed`. A client's message cannot replace a court date.
7. Otherwise save it, and mark the old one `superseded`. History stays readable.

**Reading.** `recall()` scores each fact:

```text
0.55 x relevance + 0.20 x authority + 0.15 x confidence + 0.10 x recency
```

**Context engineering** means choosing what goes into the prompt. `build_context()` adds blocks until a token limit. A fact and its qualification are one block, so shortening cannot turn "Horizon says it paid" into "it was paid".

**Experiential learning.** `engine._learn()` creates a lesson when a *check* found a problem, for example an offered passage that only says who won. `Learner.admit()` refuses a lesson that is unverified, or contains a date, amount, reference or instruction. Next time `Learner.recall()` finds it by its signature, and its `directive` adds a step to the plan.

Be exact in the viva: **the model is not retrained.** What changes is the plan.

**Limitation to admit.** Only two kinds of lesson exist today, and both are created by fixed code.

**Tests.** `test_weaker_source_cannot_replace_a_court_date`, `test_deleted_memory_stays_deleted_after_restart`, `test_a_lesson_survives_a_real_process_restart`.

### 4.6 `investigation/`: legal research (Task 3)

**Why.** A legal claim without a source is useless. A claim with a wrong source is worse.

**How**

```text
question -> split into issues -> search -> pick exact sentences
         -> model writes findings that name sentence numbers
         -> checks -> publish, hedge, or hold back
```

**Search, in `index.py`.** Two searches run together:

- **Keyword** (SQLite FTS5, ranked by BM25): exact words such as case names.
- **Vector**: similar meaning.

`search()` joins the two lists with *reciprocal rank fusion*: each result scores `1 / (60 + rank)` in each list, and the scores are added. A result that is good in both lists wins. At most two passages come from one judgment.

**Known gap.** The supplied vectors were made with the bge-m3 model, which could not be downloaded here. In its place, `search()` averages the vectors of the five best keyword hits. If keywords find nothing, the vector search has nothing to start from.

**Quotations cannot be invented.** The model sees `[E1]`, `[E2]` and returns only `"ids": ["E1"]`. Code copies the text. `span_exists()` then checks that characters `start` to `end` of the judgment are exactly that text.

**A true quotation can still be weak evidence.** So `rule_checks()` asks more:

| Check | Catches |
|---|---|
| `universal_claim` and `evidence_has_exception` | "Always" against a source that says "not absolute" |
| `drops_condition` | The source says "if established", the claim does not |
| `argument_as_holding` | A lawyer's argument shown as the court's decision |
| `outcome_only` | A paragraph that only says "appeal dismissed" |
| `numbers_ok` | A number that is not in the source |

**Try it.** Claim: "A no-dues certificate always bars a later claim." Evidence: "A no-dues certificate is not an absolute bar if it was obtained by coercion."

```text
universal_claim True, evidence_has_exception True, drops_condition True
-> contradicted, without asking the model
```

**The gate.** `gate()` combines the rules and the model's opinion. If they disagree, the claim is hedged or held back. The model alone can never make a claim "verified".

**Strategies.** `single_pass`, `iterative`, `citation_graph` and `adversarial`. The last also searches for the opposite view, and reopens once if one side is missing.

**A made-up case.** `verify_citation(index, "Imaginary Traders v Nowhere Steel (2099) 1 SCC 1")` returns `not_found`.

**Tests.** `test_altered_quote_is_unsupported`, `test_model_approval_alone_cannot_verify_an_overstated_claim`, `test_long_judgments_are_quoted_exactly_and_do_not_crowd_out_others`.

### 4.7 `workflows/`: noticing and acting (Task 4)

**Why.** A useful assistant speaks up first. A dangerous one acts first. This one speaks up, then waits for approval.

**Noticing.** `Watcher.triage()` scores a new document from 0 to 1 without a model. These are real scores from the story:

| Document | Score | Decision |
|---|---|---|
| Court notice, version 1 | 0.75, court source with a new hearing date | review |
| Client's informal date | 0.25, not a court source | defer |
| Amended court notice | 1.0, replaces a version and cancels saved work | review |

A deferred document is still saved, and is read when a later question needs the file.

**Three policies.** *Reactive* waits for a question. *Proactive* asks the model about every document. *Adaptive* uses the score. Safety steps, such as cancelling an outdated approval, happen under all three.

**Approval.** An approval stores a hash of the exact payload and the exact source versions. Change either and it no longer fits. `validate()` checks again at the moment of writing.

**The lost reply. Learn this one well.**

1. The reminder is sent and saved. The reply is lost, and the process dies.
2. Was it saved? The program cannot know. "Try again" might create a second one.
3. So the effect and its receipt are written in **one transaction**, under a unique action id.
4. After the restart, `execute()` looks for the receipt **first**. It is there, so the answer is `already_done`.

**Restart.** `WorkflowRunner.run()` saves each step before the next. After a crash it continues from the first unfinished step.

**Limitation to admit.** The calendar is a table in the same database, which is why one transaction is possible. A real calendar service needs its own idempotency key.

**Tests.** `test_lost_response_is_reconciled_not_repeated`, `test_source_changed_during_the_write_blocks_it`, `test_one_correct_effect_after_lost_response_and_restart`.

### 4.8 `evaluation/`: measuring and improving (Task 5)

**Why.** "It looks good" is not evidence.

**Metrics.** `metrics.py` always keeps the numerator and denominator. "2 of 3" is honest. "67%" alone hides how small it is.

**Four evaluators** judge the same saved runs, in `evaluators.py`:

| Evaluator | Looks at | Weakness |
|---|---|---|
| Outcome only | What the agent says about itself | Believes a false "success" |
| State rules | What was really saved | Cannot judge writing |
| Model judge | Everything, as text | Can be wrong, and is slow |
| Hybrid | Rules first, then the model for free text | Has both weaknesses, less often |

**Prompt improvement**, in `optimize()`:

1. Score the current instruction on *development* examples.
2. Give the model the **types** of failure, never the examples, and ask for a better instruction.
3. Score the new one on development **and** *held-out* examples.
4. `gate()` promotes it only if development improved, held-out did not get worse, and no additional false claim was accepted.
5. Every version is kept. `rollback()` restores the previous one.

**Why three sets?** If you practise on the exam paper, your mark says nothing. Development is practice, held-out is a mock exam, and the final set is used once.

**Isolation.** The two assignment answer files are never read by the application, its tests or its experiments. Only the supplied checker opens the common-case answers, in its own process.

**Tests.** `test_regressing_prompt_is_rejected`, `test_rules_catch_deceptive_success_that_outcome_misses`, `test_evaluation_only_files_are_never_referenced`.

### 4.9 Supporting files

| File | Job |
|---|---|
| `facts.py` | Reads dates, times and amounts, scores source authority, detects instructions hidden in documents. |
| `workspace.py` | Saves document versions and briefs. Old versions stay readable. |
| `db/database.py`, `schema.sql` | SQLite, transactions, and an audit log that cannot be edited. |
| `ingest.py` | Builds the judgment library once, and checks every hash and offset. |
| `api/app.py`, `api/static/` | The web server and the page. |
| `cli/main.py` | The terminal commands. |
| `common/` | Runs both systems on the supplied common cases, under the same limits. |

---

## 5. Exercises

Do these yourself. They prepare you better than reading.

1. Run `VAIDH_LLM_PROVIDER=mock vaidh query "When is the hearing?" --actor meera`. Explain the answer.
2. In `memory/store.py`, find the line that stops a client's message replacing a court date.
3. In `workflows/approvals.py`, move the receipt lookup below the write, then run `pytest tests/failure`. Two tests fail. Why does the database itself refuse the second write? Undo your change.
4. Change `threshold` in `Watcher.review()` from 0.4 to 0.2. Which document from the table above is now reviewed?
5. Write down one thing you would build differently. Examiners often ask.
