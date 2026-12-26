# Architecture

One application, one database, one set of access rules. The five tasks are parts of the same request path.

**The rule behind the design: the model proposes, and ordinary code decides.** The model reads, plans, writes sentences and gives opinions. Code decides who may read what, whether a quotation is real, whether an approval matches, and whether an action happened.

## 1. The whole system

```mermaid
flowchart TB
  UI[Web page] --> API[FastAPI service] --> ENG
  CLI[Command line] --> ENG[Engine]
  BENCH[Common-case adapter] --> SB[Sandbox agents]
  ENG --> AG[Specialists, Investigator, Watcher]
  AG <-->|text in, proposals out| MOD
  SB <-->|text in, proposals out| MOD[Models: Qwen3-1.7B and Qwen3-4B]
  AG & SB --> GATE{{Access gate}}
  ENG --> RUN[Workflow runner] --> ACT[Action service]
  GATE --> WS[(Workspace database)]
  AG --> LIB[(Judgment library)]
  ACT -->|approved actions only| WS
```

The models are outside the trusted part. They receive text and return proposals. They have no path to the database or to the action service.

The page and the command line use the same engine. The common-case adapter gives each case its own database, but uses the same document store, memory, access gate, action service and model client.

## 2. Orchestration (Task 1)

```mermaid
flowchart TD
  U[Request and person] --> E[Estimate: complexity and capabilities]
  L[(Lessons)] --> P
  E --> P[Plan]
  P -->|clear wording| RULE[Rule plan]
  P -->|unclear or complex| MODEL[Model plan]
  RULE & MODEL --> V[Repair: unknown steps, missing inputs, cycles]
  V --> R{Route}
  R -->|one step| S[Direct]
  R -->|steps need each other| Q[Sequential]
  R -->|independent steps| PA[Parallel]
  S & Q & PA --> C[Run ready steps]
  C -->|a new document arrived| C
  C -->|a step failed| N[Note the gap, continue]
  C & N --> A[Compose answer] --> D[Disclosure guard] --> O[Answer]
  C -.every step.-> T[(Trace)]
```

| Piece | File | What it decides |
|---|---|---|
| Estimator | `orchestrator/estimator.py` | Complexity and likely capabilities, from wording |
| Router and planner | `orchestrator/router.py` | The valid plan, the mode and the model tier |
| Engine | `orchestrator/engine.py` | Which steps are ready. If a document arrives, only the steps that read documents run again. |
| Specialists | `orchestrator/specialists.py`, `matter_analyst.py` | Facts, the two-sided comparison, drafting |
| Baseline | `orchestrator/single_agent.py` | Nothing in advance: one model with all tools, for comparison |

Calls to models on the same computer take turns (`_turn` in `llm/client.py`). Two servers computing at once on four cores nearly stopped each other. Parallel steps still overlap in everything else.

## 3. Memory (Task 2)

```mermaid
stateDiagram-v2
  [*] --> active: value found in a permitted source
  [*] --> unconfirmed: weaker or tentative source
  [*] --> rejected: not in source, an instruction, or deleted before
  unconfirmed --> active: a stronger source confirms it
  active --> superseded: newer version or stronger source
  active --> stale: its source document was replaced
  active --> deleted: a person asks
  deleted --> [*]: a hash stops it being learned again
```

- **Working memory**: the context for one request, inside a token limit (`retriever.py`, `compressor.py`).
- **Semantic memory**: facts, each with source, version, quotation, authority and scope (`store.py`).
- **Episodic memory**: lessons that were checked, without client data (`learner.py`). A lesson can add a planned step or change the research method, and nothing else.

Everything is in SQLite, so it survives a restart.

## 4. Evidence retrieval (Task 3)

```mermaid
flowchart LR
  Q[Proposition] --> I[Issues to search]
  I --> K[Keyword search, FTS5] & VEC[Vector search]
  K & VEC --> F[Join ranks, at most 2 passages per judgment]
  F --> X[Best exact sentences, numbered]
  X --> W[Model writes findings with sentence numbers]
  W --> V1{Quotation at that exact position?}
  V1 -->|no| H[Held back]
  V1 -->|yes| V2{Wording rules}
  V2 -->|clear overstatement| H
  V2 --> V3[Model's opinion]
  V3 -->|agrees| OK[Published with source]
  V3 -->|partly| HG[Published as partly supported]
  V3 -->|disagrees| H
  H & OK -->|one side is missing| R[Search once more for that side] --> X
```

The model never supplies a quotation. Code copies it from the judgment (`investigation/extractor.py`, `verifier.py`).

## 5. Noticing and acting (Task 4)

```mermaid
sequenceDiagram
  participant D as New document
  participant W as Watcher
  participant L as Lead lawyer
  participant X as Runner
  participant DB as Ledger
  D->>W: score relevance, then review or defer
  W->>L: proposal with exact payload and source versions
  L->>X: approve
  X->>DB: is there already a receipt?
  X->>X: read the source versions again
  alt a source changed
    X-->>L: stale, here is a revised proposal
  else unchanged
    X->>DB: effect and receipt in one transaction
    Note over X,DB: reply lost or process killed: restart, read the ledger, do not write again
  end
```

Every step is saved before the next begins (`workflows/runner.py`). An approval covers one exact payload and one set of source versions (`workflows/approvals.py`).

## 6. Evaluation and prompt improvement (Task 5)

```mermaid
flowchart LR
  RUNS[(Saved runs)] --> E1[Outcome only] & E2[State rules] & E3[Model judge] & E4[Rules, then judge]
  E1 & E2 & E3 & E4 --> CMP[Compare with labels]
  DEV[(Development examples)] --> S1[Score current instruction]
  S1 -->|types of failure only| GEN[Model writes a new instruction]
  GEN --> LEAK{Copies an example?}
  LEAK -->|yes| REJ[Reject]
  LEAK -->|no| S2[Score on development and held-out]
  HO[(Held-out examples)] --> S2
  S2 --> G{Better, and nothing worse?}
  G -->|yes| PRO[Promote, old version kept]
  G -->|no| REJ
  PRO -->|later problem| RB[Roll back]
  FIN[(Final examples)] -.scored after all decisions.-> REPORT[Report]
  ANS[(Evaluation answers)] -.supplied checker only.-> REPORT
```

`evaluation/metrics.py` keeps the numerator and denominator of every metric. An empty denominator is reported as "n/a", not zero.

## Storage

One SQLite file per workspace (`db/schema.sql`), and a separate file for the judgment library. Documents, memories, traces, workflow steps, approvals, effects, access decisions and instruction versions are all tables that can be inspected.
