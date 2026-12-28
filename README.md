# VAIDH

[![CI](https://github.com/SUBHA22-CODER/VAIDH-AI/actions/workflows/ci.yml/badge.svg)](https://github.com/SUBHA22-CODER/VAIDH-AI/actions/workflows/ci.yml)

**An agentic assistant for a small legal team.** VAIDH reads a matter's file, researches judgments, tracks facts as they change, and prepares actions for a lawyer to approve.

It is built on one rule: **the model proposes, and ordinary code decides.** The model reads, plans and drafts. Code checks quotations, permissions, approvals and saved actions.

![VAIDH overview page](docs/screenshots/after/overview-1440.png)

> Student project using fictional matters and supplied judgments. It does not give legal advice and is not intended for real client files.

**Contents:** [Highlights](#highlights) | [Architecture](#architecture) | [Models](#models) | [Quick start](#quick-start) | [Usage](#usage) | [Results](#results) | [Testing](#testing) | [Limitations](#limitations) | [Documentation](#documentation)

## Highlights

- **Quotations are copied by code.** The model picks sentence numbers. Code copies the exact text and its position from the judgment.
- **Claims are checked against their source.** The checker must quote the deciding words and name any change in meaning before it gives a verdict.
- **VAIDH attacks its own answers.** Fixed rules create false versions of a verified claim, and the page counts how many the checker lets through.
- **Access is enforced outside the prompt.** Database queries are filtered by person and matter before any text reaches the model.
- **Actions need approval.** An approval covers one exact action and one set of source versions. If a source changes, the approval no longer applies.
- **Actions survive a crash.** The effect and its receipt are saved in one transaction, so a restart does not repeat an action.
- **Failures are visible.** If a model does not answer, simple rules take over and the answer says so.

## Architecture

```mermaid
flowchart TB
  UI["Web page"] --> API["FastAPI service"]
  API --> ENG["Orchestration engine"]
  CLI["Command line"] --> ENG
  ENG --> EXEC["Specialists: facts, research, drafting, watching"]
  EXEC <-->|"text in, proposals out"| LLM["Gemini or local models"]
  EXEC --> GATE{{"Access gate and checks in code"}}
  GATE --> WS[("Workspace, SQLite")]
  EXEC --> LIB[("Judgment library, SQLite FTS5")]
  ENG --> WF["Workflow runner"]
  WF -->|"approved and current only"| ACT["Action ledger"]
  ACT --> WS
```

The models sit outside the trusted boundary. They have no direct path to the database or to the action service.

| Capability | What it does | Code |
|---|---|---|
| Orchestration | Estimates a request, plans it, repairs the plan and runs independent steps in parallel | [`orchestrator/`](src/vaidh/orchestrator) |
| Memory | Keeps facts with source, version and authority, and reuses checked lessons | [`memory/`](src/vaidh/memory) |
| Investigation | Searches both sides of a question and checks every claim | [`investigation/`](src/vaidh/investigation) |
| Workflow | Watches new documents, proposes actions and recovers after a crash | [`workflows/`](src/vaidh/workflows) |
| Evaluation | Compares evaluators, and tests a new prompt before it is used | [`evaluation/`](src/vaidh/evaluation) |

**Stack:** Python 3.11+, FastAPI, Pydantic, SQLite, NumPy, and plain HTML, CSS and JavaScript. There is no agent framework and no front-end build step. See [Architecture](docs/ARCHITECTURE.md) for six detailed diagrams.

## Models

VAIDH works with any OpenAI-compatible server. Each request uses one of two tiers, set in `.env`.

| Tier | Used for | Current model |
|---|---|---|
| Fast | Planning and short answers | `gemini-3.1-flash-lite` |
| Reasoning | Research, claim checking and drafting | `gemini-3.5-flash-lite` |

**Which model produced which result?** The claim checker was measured on `gemini-3.5-flash-lite`. The earlier experiments in [Results](docs/RESULTS.md) were measured on local Qwen3 models (1.7B and 4B) and have not been repeated on Gemini.

## Quick start

**You need** Python 3.11 or later and the assignment dataset, unpacked into `data/VAIDH_Agentic_AI_Data_230/`. The dataset is not in this repository.

**1. Install**

```bash
git clone https://github.com/SUBHA22-CODER/VAIDH-AI.git
cd VAIDH-AI
python -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"
cp .env.example .env
```

**2. Choose a model** by editing `.env`:

```ini
VAIDH_LLM_PROVIDER=auto
VAIDH_FAST_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai
VAIDH_FAST_MODEL=gemini-3.1-flash-lite
VAIDH_REASONING_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai
VAIDH_REASONING_MODEL=gemini-3.5-flash-lite
VAIDH_LLM_API_KEY=your-key
```

| Alternative | Setting |
|---|---|
| Local models | Point both base URLs at Ollama or `llama.cpp`. `.env.example` starts with Ollama. |
| No model | Set `VAIDH_LLM_PROVIDER=mock`. Fixed rules answer instead. |

With Gemini, the text of a request is sent to Google. Local models keep it on your computer.

**3. Build the library and start**

```bash
vaidh ingest
vaidh serve
```

Open <http://127.0.0.1:8000>. The API reference is at `/docs`.

## Usage

Choose a person under *Working as*. Each one has different rights.

| Page | What to try |
|---|---|
| Overview | See what changed and what needs attention |
| Matter file | Play the story one event at a time, or add a document |
| Research | Read each finding beside the exact words of the judgment |
| Challenge | Change a true claim and see whether VAIDH notices |
| Agent runs | Inspect the plan and every recorded step |
| Decisions | Approve or reject a proposed action, as Nisha |
| Memory | See the facts, their sources and what they replaced |
| Evaluation | Run checks and compare prompt versions |
| System | Check the models and each person's rights |

**Command line**

```bash
vaidh query "What invoice amount does Aster claim?" --actor arjun
vaidh watch --policy adaptive          # replay the story, including a real restart
python scripts/run_demo.py             # all five capabilities; --fast uses no model
```

**API.** Requests need an `X-Actor` header:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/query \
  -H "Content-Type: application/json" -H "X-Actor: arjun" \
  -d '{"query": "What invoice amount does Aster claim?"}'
```

## Results

| Test | Model | Compared with | VAIDH |
|---|---|---|---|
| Common cases passed, of 12 | Qwen3 | 2 (single agent) | **8** |
| Right claims accepted | Gemini | 33 of 35 (earlier checker) | **35 of 35** |
| Wrong claims accepted | Gemini | 2 of 35 (earlier checker) | **1 of 37** |
| Claims sent to a person | Gemini | 16 of 70 (earlier checker) | **0 of 72** |

The claim rows use 72 claims that were kept out of tuning. The earlier checker left two of them unmeasured. The samples are small, the claims and labels were written with AI help, and the change in wrong claims accepted is too small to count as an improvement.

Some ideas did not work. Structured memory answered no better than recent history, and searching for the opposite view found no more adverse evidence than a single search. These results, and the runs marked invalid, are in [Results](docs/RESULTS.md) and [Claim checker](docs/CLAIM_CHECKER.md).

To repeat the experiments, see [`scripts/run_experiments.py`](scripts/run_experiments.py) and [`experiments/`](experiments).

## Testing

```bash
pytest
```

The tests use fixed rules, so they need no model. They check the software, not the quality of a model's answers. The last full run, on Windows 11 on 28 December 2026, had 334 passed and 1 skipped.

- Browser tests also need `pip install -e ".[e2e]"` and Chrome.
- Tests that need the dataset are skipped when it is missing, as they are in CI.

## Limitations

- **No sign-in.** Anyone who can reach the server can choose any person, so keep it on `127.0.0.1`.
- **Simulated actions.** Reminders, tasks and messages are saved locally. Nothing is sent.
- **Narrow matter facts.** They cover invoice, payment, certificate and hearing disputes.
- **Claim checker.** It can miss a condition that was left out. A fix is included but switched off, because it has not been measured on a real model.
- **Free Gemini limits.** When the daily limit is used up, rules answer until it resets.

See [Limitations](docs/LIMITATIONS.md) and [Security review](docs/SECURITY_REVIEW.md) for the full lists.

## Troubleshooting

| Message | What to do |
|---|---|
| "ran on simple rules because the model did not answer" | Open the System page. The model is unreachable or its daily limit is used up. |
| "research library is not built yet" | Put the dataset under `data/` and run `vaidh ingest`. |
| "Send an X-Actor header" | Add `-H "X-Actor: arjun"` to the request. |
| "Invalid host header" | Open the page through `127.0.0.1` or `localhost`. |

Restart `vaidh serve` after changing `.env`.

## Project structure

```text
src/vaidh/      Application code, one folder for each capability
tests/          Unit, integration, failure and browser tests
experiments/    Comparison scripts and custom cases
results/        Raw results, including runs marked invalid
docs/           Design, results, security and study guides
scripts/        Demo, data loading, load test and experiment runner
agent.py        Entry point for the supplied benchmark
baseline.py     Single-agent baseline for the same benchmark
```

## Documentation

| Topic | Documents |
|---|---|
| Design | [Architecture](docs/ARCHITECTURE.md), [Technical decisions](docs/TECHNICAL_DECISIONS.md), [Design system](docs/DESIGN_SYSTEM.md) |
| Evidence | [Results](docs/RESULTS.md), [Claim checker](docs/CLAIM_CHECKER.md), [Claim labels to review](docs/CLAIM_LABEL_REVIEW.md), [Test coverage](docs/TEST_COVERAGE.md), [Performance](docs/PERFORMANCE_REPORT.md) |
| Quality and security | [Engineering audit](docs/ENGINEERING_AUDIT.md), [Security review](docs/SECURITY_REVIEW.md), [Limitations](docs/LIMITATIONS.md) |
| Assignment | [Requirement mapping](docs/ASSIGNMENT_MAPPING.md), [Progress log](PROGRESS.md) |

All documents are in [`docs/`](docs).

## Credits

**AI assistance.** The code, tests, experiment labels and documentation were developed with Claude Code (Anthropic) from the assignment brief and the author's prompts. Antigravity helped with repository setup. The author writes the handwritten report, using AI-prepared study notes, and records the demonstration video.

**Models and data.** Google Gemini, and Qwen3 (Alibaba Cloud, Apache 2.0) through [llama.cpp](https://github.com/ggml-org/llama.cpp). The dataset and its `BAAI/bge-m3` vectors were supplied with the assignment.

**Web page.** Designed with Claude Code and the [Taste Skill](https://github.com/Leonxlnx/taste-skill). Typefaces: STIX Two Text, Public Sans and IBM Plex Mono (SIL Open Font License). Photographs: Carol M. Highsmith, Library of Congress, public domain.
