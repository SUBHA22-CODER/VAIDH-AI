# VAIDH

An agentic assistant for a small legal team. It reads a matter's file, researches judgments, remembers what was agreed, notices when a new document changes something, and prepares actions for a lawyer to approve.

This is a student project built on fictional matters and supplied judgments. It does **not** give legal advice and is **not** intended for production use with real client files or on an untrusted network.

## Table of Contents

- [Problem Statement](#problem-statement)
- [Project Objectives](#project-objectives)
- [Key Features](#key-features)
- [The Five Capabilities](#the-five-capabilities)
- [Architecture Overview](#architecture-overview)
- [Technology Stack](#technology-stack)
- [Repository Structure](#repository-structure)
- [Prerequisites](#prerequisites)
- [Installation](#installation)
- [Environment Configuration](#environment-configuration)
- [Running the Web App and Backend](#running-the-web-app-and-backend)
- [CLI Usage](#cli-usage)
- [API Usage](#api-usage)
- [Example Workflows](#example-workflows)
- [Testing](#testing)
- [Benchmark Reproduction](#benchmark-reproduction)
- [Screenshots](#screenshots)
- [Known Limitations](#known-limitations)
- [Security Considerations](#security-considerations)
- [Troubleshooting](#troubleshooting)
- [Documentation Index](#documentation-index)
- [AI Assistance Disclosure](#ai-assistance-disclosure)
- [Acknowledgements](#acknowledgements)

## Problem Statement

A legal dispute can last for months. The file grows, dates change, and different people hold conflicting versions of the facts. A language model can read all of it quickly, but it can also invent a quotation, repeat an outdated date, leak one client's file to another, or claim an action was saved when it was not.

VAIDH is built around one core rule: **the model proposes, and ordinary code decides.** The model reads, plans, and drafts. Deterministic code checks every source citation, permission, approval, and persisted action.

## Project Objectives

- Combine adaptive orchestration, versioned memory, grounded legal research, proactive workflows, and rigorous evaluation in one cohesive application.
- Enforce strict matter-level and visibility-level access boundaries outside the LLM prompt.
- Ensure published legal claims point to exact character offsets inside supplied judgments.
- Persist approved actions with idempotent receipts and crash recovery without duplicate effects.
- Measure proposed strategies fairly against baselines and report both successes and failed hypotheses transparently.

## Key Features

- **Single unified engine** shared by the FastAPI service, browser UI, and CLI.
- **Exact source grounding:** the model selects sentence IDs; code copies the exact quotation and character offsets directly from the judgment.
- **Role and matter isolation:** `X-Actor` loads server-side rights for 6 fixture actors; SQL queries filter rows before they ever reach the model.
- **Human-in-the-loop approvals:** the model has no tool path to execute reminders, tasks, or messages without an explicit approval matching the current source versions.
- **Crash-safe action ledger:** effects and receipts commit in one SQLite transaction, surviving lost replies and process restarts without duplicates.
- **Local-first inference:** works with any OpenAI-compatible server (`llama.cpp`, Ollama) plus a marked `mock` rule mode for software verification without models.
- **No agent framework:** plain, auditable Python code using FastAPI, SQLite FTS5, Pydantic, NumPy, and vanilla HTML/CSS/JS.
- **Challenge page:** change a true claim and see if VAIDH notices, or let it attack its own findings with false versions and count what it misses. See [docs/CLAIM_CHECKER.md](docs/CLAIM_CHECKER.md).

## The Five Capabilities

| Capability | What it does | Primary module |
|---|---|---|
| **1. Orchestration** | Estimates request complexity, builds and repairs plans, and runs independent steps in parallel. | `src/vaidh/orchestrator/` |
| **2. Memory and learning** | Stores facts with source, version, and authority; supersedes stale facts; reuses checked lessons without retraining the model. | `src/vaidh/memory/` |
| **3. Legal investigation** | Searches both sides of a question (keyword FTS5 + vector search); every published claim points to exact characters in a judgment. | `src/vaidh/investigation/` |
| **4. Proactive workflow** | Watches incoming documents, proposes actions with source versions, waits for approval, and recovers from crashes without duplicate actions. | `src/vaidh/workflows/` |
| **5. Evaluation** | Compares four evaluators on frozen traces and tests candidate prompt revisions against a gate before promotion. | `src/vaidh/evaluation/` |

## Architecture Overview

```mermaid
flowchart TB
  UI["Web Dashboard (HTML/CSS/JS)"] --> API["FastAPI Service"]
  CLI["CLI (vaidh)"] --> ENG["Orchestration Engine"]
  API --> ENG
  ENG --> PLAN["Estimate, Plan & Repair"]
  PLAN --> EXEC["Specialists, Investigator & Watcher"]
  EXEC <-->|"text in, proposals out"| LLM["Local OpenAI-compatible LLMs"]
  EXEC --> GATE{{"Access Gate & Checks in Code"}}
  GATE --> WS[("Workspace DB (SQLite)")]
  EXEC --> LIB[("Judgment Library (SQLite FTS5)")]
  ENG --> WF["Workflow Runner"]
  WF -->|"approved & current only"| ACT["Action Ledger (SQLite)"]
  ACT --> WS
```

Models sit strictly outside the trusted boundary: they receive permitted text and return structured proposals, with no direct path to the database or action service. Six detailed architecture diagrams matching the real code are available in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Technology Stack

| Layer | Technology |
|---|---|
| Language & runtime | Python 3.11+ (benchmark runs executed on Python 3.13, Linux) |
| Backend API | FastAPI, Uvicorn, Pydantic v2, pydantic-settings, HTTPX |
| Frontend UI | Vanilla HTML, CSS, and JavaScript served directly from FastAPI (`src/vaidh/api/static/`). See [docs/DESIGN_SYSTEM.md](docs/DESIGN_SYSTEM.md) |
| Storage & search | SQLite with FTS5 full-text search, NumPy (for saved vector retrieval) |
| Document parsing & config | PyMuPDF, PyYAML |
| Local LLM serving | OpenAI-compatible endpoints — `llama.cpp` (`Qwen3-1.7B` & `Qwen3-4B-Instruct-2507` for reported results) or Ollama |
| Testing | pytest, pytest-asyncio, Playwright (optional browser tests) |

## Repository Structure

The repository preserves the canonical `src/vaidh/` Python package layout so package imports, benchmark adapters, code hashes, and documentation references remain stable.

```text
vaidh/
├── .github/
│   └── workflows/ci.yml        # Automated import & pytest checks (mock mode)
├── configs/
│   └── experiment_default.yaml # Default experiment settings and model specs
├── docs/                       # Architecture, results, security, viva & study guides
├── experiments/                # Comparison scripts, custom cases, frozen traces
├── results/                    # Reproducibility CSVs, tables, logs & invalid/earlier archives
├── scripts/
│   ├── build_zip.py            # Submission archive builder
│   ├── ingest_data.py          # Corpus ingestion helper
│   ├── load_test.py            # Latency, throughput and memory of a running server
│   ├── run_demo.py             # End-to-end 5-task demonstration runner
│   └── run_experiments.py      # Reproduces reported comparisons
├── src/vaidh/
│   ├── api/                    # FastAPI app and static web UI (HTML/CSS/JS)
│   ├── cli/                    # `vaidh` command-line entry point
│   ├── common/                 # Sandbox, baseline & proposed common-case adapters
│   ├── db/                     # SQLite schema and database helpers
│   ├── evaluation/             # Metrics, evaluators, prompt registry & optimizer
│   ├── investigation/          # FTS5/vector search, sentence extraction & verifier
│   ├── llm/                    # Unified async OpenAI-compatible client & fallback rules
│   ├── memory/                 # Store, retriever, compressor & lesson learner
│   ├── orchestrator/           # Estimator, router, engine, specialists & baseline agent
│   ├── schemas/                # Pydantic data contracts
│   └── workflows/              # Watcher, approvals, runner, story replay & action tools
├── tests/
│   ├── unit/                   # Foundation, memory, orchestration & scoring tests
│   ├── integration/            # API/CLI, common adapter, evaluation, scenarios & story tests
│   ├── failure/                # Fault, timeout & outage recovery tests
│   └── e2e/                    # The web page in a real browser (needs the `e2e` extra)
├── agent.py                    # Common benchmark entry point (proposed system)
├── baseline.py                 # Common benchmark entry point (single-agent baseline)
├── pyproject.toml              # Package metadata, dependencies & pytest config
├── .env.example                # Safe environment variable template
├── .gitignore                  # Excludes secrets, data/, var/, .venv/, eval-only files
├── PROGRESS.md                 # Chronological verification and fix log
└── README.md
```

> **Note:** `data/` (assignment corpus), `var/` (local SQLite state and cache), `.env`, and `.venv/` are excluded from Git. Evaluation-only files are never stored in or uploaded to this repository.

## Prerequisites

- **Python 3.11 or later** (reported benchmark runs tested on Linux with Python 3.13; offline suite and server startup verified on Windows 11 with Python 3.11)
- **For real local models:** ~10 GB free RAM for both models and ~4 GB free disk space
- **Assignment dataset:** unpacked locally into `data/VAIDH_Agentic_AI_Data_230/` (excluded from Git; **do not** place evaluation-only answer files inside this folder)

You can run the software, unit tests, and offline demos without any LLM server using `VAIDH_LLM_PROVIDER=mock`.

## Installation

From the project root (`vaidh/`):

**Linux / macOS**

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

**Windows, the short way:** double-click `start_windows.bat`. It installs VAIDH, builds the library, creates `.env` and opens the web page. Without a model server it uses the offline rules. The file itself has not been tested on Windows. The steps below do the same by hand.

**Windows (PowerShell)**

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

**Build the judgment library** (once, after placing the assignment dataset under `data/VAIDH_Agentic_AI_Data_230/`):

```bash
vaidh ingest
```

**Create your local environment file:**

```bash
# Linux / macOS
cp .env.example .env

# Windows PowerShell
Copy-Item .env.example .env
```

## Environment Configuration

All settings in `.env` are prefixed with `VAIDH_` (see [.env.example](.env.example)).

| Variable | Default in `.env.example` | Purpose |
|---|---|---|
| `VAIDH_DATA_DIR` | `data/VAIDH_Agentic_AI_Data_230` | Path to the supplied dataset directory |
| `VAIDH_STATE_DIR` | `var` | Local directory for SQLite databases and LLM cache |
| `VAIDH_LLM_PROVIDER` | `auto` | `auto` (real model with marked fallback), `openai` (error if unreachable), or `mock` (offline rules) |
| `VAIDH_FAST_BASE_URL` | `http://127.0.0.1:11434/v1` | OpenAI-compatible URL for the fast model tier |
| `VAIDH_FAST_MODEL` | `qwen3:1.7b` | Model name/alias for the fast tier |
| `VAIDH_REASONING_BASE_URL` | `http://127.0.0.1:11434/v1` | OpenAI-compatible URL for the reasoning model tier |
| `VAIDH_REASONING_MODEL` | `qwen3:4b-instruct` | Model name/alias for the reasoning tier |
| `VAIDH_LLM_API_KEY` | *(empty)* | Optional bearer key for hosted OpenAI-compatible APIs (never commit) |
| `VAIDH_ENCODER` | `auto` | Query encoder for saved vectors: `auto`, `bge-m3`, or `prf` |
| `VAIDH_LLM_LOCAL_PARALLEL` | `1` | Concurrent calls to local models (keep `1` on shared CPUs) |
| `VAIDH_LLM_STRICT` | `0` | Set `1` for measured runs so outages fail instead of falling back |
| `VAIDH_ALLOWED_HOSTS` | `127.0.0.1,localhost` | Allowed `Host` headers for DNS-rebinding protection |

### Option A: `llama.cpp` (used for reported benchmark results)

Start each Q4_K_M model in its own terminal:

```bash
llama-server -m qwen3-1.7b-q4.gguf --alias qwen3-1.7b --port 8081 -c 6144 -np 1 -t 4 --cache-ram 0 --reasoning-budget 0
```

```bash
llama-server -m qwen3-4b-q4.gguf --alias qwen3-4b-instruct-2507 --port 8082 -c 6144 -np 1 -t 4 --cache-ram 0 --reasoning-budget 0
```

Then configure `.env`:

```text
VAIDH_FAST_BASE_URL=http://127.0.0.1:8081/v1
VAIDH_FAST_MODEL=qwen3-1.7b
VAIDH_REASONING_BASE_URL=http://127.0.0.1:8082/v1
VAIDH_REASONING_MODEL=qwen3-4b-instruct-2507
```

### Option B: Ollama

Point `VAIDH_FAST_BASE_URL` and `VAIDH_REASONING_BASE_URL` to `http://127.0.0.1:11434/v1` and set `VAIDH_FAST_MODEL` / `VAIDH_REASONING_MODEL` to models installed locally (for example, `llama3.2:1b` and `llama3.2:3b`). Note that all reported numbers in [docs/RESULTS.md](docs/RESULTS.md) were measured with Qwen3 via `llama.cpp`, not Ollama.

### Option C: Google Gemini

Point both base URLs to `https://generativelanguage.googleapis.com/v1beta/openai`, choose two Gemini models and put your key in `.env`, never in a tracked file. The text of the matter is then sent to Google. The web page was tested with `gemini-3.1-flash-lite` and `gemini-3-flash-preview`. A full brief was also run with `gemini-3.5-flash-lite` as the reasoning model. The free tier allows only 20 requests a day for `gemini-3-flash-preview`. Restart `vaidh serve` after changing `.env`. The numbers in [docs/RESULTS.md](docs/RESULTS.md) were not measured with Gemini.

### Option D: No models (offline rule mode)

Set `VAIDH_LLM_PROVIDER=mock` in `.env`. Deterministic rules respond in place of LLMs so you can explore the UI, workflows, and tests without running a model server.

## Running the Web App and Backend

The frontend is plain HTML, CSS, and JavaScript served directly by the FastAPI backend—there is **no separate Node/npm build step**.

```bash
vaidh serve
```

Then open:

- **Web dashboard:** `http://127.0.0.1:8000`
- **Interactive API docs:** `http://127.0.0.1:8000/docs`
- **Health check:** `http://127.0.0.1:8000/health`

Choose a person under *Working as* in the dashboard to switch between views and permissions:

| Page | What to try |
|---|---|
| **Overview** | See what needs attention and what changed |
| **Matter file** | Play the story timeline one event at a time, or add a document |
| **Research** | Ask a question and read each finding beside the exact words of the judgment |
| **Agent runs** | Inspect the plan, the agents, and every recorded step |
| **Decisions** | Approve or reject a proposed action (as **Nisha**) |
| **Memory** | Inspect active facts, their sources, and what they replaced |
| **Evaluation** | Run evaluation checks and inspect instruction versions |
| **System** | Check the models, see each person's rights, clear the workspace |

## CLI Usage

| Command | Purpose |
|---|---|
| `vaidh ingest` | Build the SQLite judgment library from the dataset |
| `vaidh serve --host 127.0.0.1 --port 8000` | Start the FastAPI server and web dashboard |
| `vaidh query "What invoice amount does Aster claim?" --actor arjun` | Ask a single question through the engine |
| `vaidh watch --policy adaptive` | Replay the story timeline with a real process restart |
| `vaidh eval --suite smoke` | Run routing, retrieval, and safety checks |
| `vaidh optimize-prompts` | Propose, test, and promote or reject a prompt revision |
| `vaidh benchmark --task research --output out.jsonl` | Run the supplied research questions |
| `python scripts/run_demo.py` | Run all five capabilities end-to-end (`--fast` uses offline rules) |

Commands exit with code `0` on success and non-zero on failure.

## API Usage

Every protected API request requires an `X-Actor` header naming one of the actors returned by `GET /api/v1/actors` (missing identity returns `401`).

```bash
curl -s -X POST http://127.0.0.1:8000/api/v1/query \
  -H "Content-Type: application/json" \
  -H "X-Actor: arjun" \
  -d '{"query": "What invoice amount does Aster claim?"}'
```

| Route | Method | Purpose |
|---|---|---|
| `/health` | `GET` | Database, judgment library, encoder, and model status |
| `/api/v1/actors` | `GET` | List available demo actors and their server-side rights |
| `/api/v1/query` | `POST` | Submit a question through the orchestration engine |
| `/api/v1/requests` | `GET` | List recent requests for the current actor |
| `/api/v1/traces/{request_id}` | `GET` | Inspect every traced step and metrics for one request |
| `/api/v1/matters/ingest-event` | `POST` | Ingest a new matter document |
| `/api/v1/approvals` | `GET` | List pending and past action proposals |
| `/api/v1/approvals/{id}/decide` | `POST` | Approve or reject a proposal |

## Example Workflows

1. **Cross-matter isolation check:** Run a query as `arjun` (Matter A) and then as `farah` (Matter B) to confirm neither sees the other's documents or memories.
2. **Grounded dual-sided brief:** Ask *"What are the parties' positions on the payment, and which judgments discuss no-dues certificates?"* and inspect held-back vs. published claims in *Agent runs*.
3. **Stale approval & crash recovery:** Run `vaidh watch --policy adaptive` (or step through **Matter file** → **Decisions** in the UI) to see an outdated approval rejected after a notice update and a single saved action after a simulated lost reply and worker restart.
4. **Prompt promotion gate:** Run `vaidh optimize-prompts` to test a candidate `claim_verifier` instruction and verify it is promoted only when it passes the gate.

## Testing

```bash
pytest
```

The test suite runs offline using marked mock rules (no LLM server required) and covers unit logic, failure/outage handling, matter isolation, the FastAPI service, CLI exit codes, and full story replay with a real process restart. The browser tests need `pip install -e ".[e2e]"` and Chrome, and skip without them. Tests marked `@needs_data` skip gracefully when the assignment dataset has not been ingested.

## Benchmark Reproduction

Both Qwen3 `llama-server` instances must be running, and jobs must run sequentially (one at a time).

```bash
python scripts/run_experiments.py
```

Run selected steps by passing names, for example:

```bash
python scripts/run_experiments.py ablation t1
```

Configuration defaults live in [configs/experiment_default.yaml](configs/experiment_default.yaml).

To run the common-case benchmark against the supplied checker, keep the evaluation-only answer file **outside** this repository and pass its external path:

```bash
export VAIDH_LLM_STRICT=1
D=data/VAIDH_Agentic_AI_Data_230/common
python $D/check.py --cases $D/cases.json --expected /path/outside/expected.json --output proposed.json --timeout 180 --agent python agent.py
```

Use `baseline.py` with a separate output file for the baseline, and add `--repeat 3 --only C10 C12` before `--agent` for the repeated runs.

Measured findings—including failed hypotheses and invalidated runs—are documented in [docs/RESULTS.md](docs/RESULTS.md), with raw records under [results/](results/) and [results/results.csv](results/results.csv).

## Screenshots

![Overview](docs/screenshots/after/overview-1440.png)

![Research](docs/screenshots/after/research-1366.png)

All eight pages at five widths are in [docs/screenshots/after](docs/screenshots/after). The earlier page is in [docs/screenshots/before](docs/screenshots/before).

## Known Limitations

- **No real authentication:** anyone who can reach the server can select any demo actor. Keep the server bound to `127.0.0.1`.
- **Simulated external actions:** calendars, tasks, and outbox messages are local SQLite tables; nothing is sent externally.
- **CPU-bound small models:** a full brief takes roughly two minutes with local 1.7B/4B models; concurrent external calls contend on CPU.
- **Query encoder fallback:** `bge-m3` vectors fall back to `prf` unless optional `sentence-transformers` is installed and available.
- **Small, author-labelled evaluations:** benchmark comparisons should be read as observations rather than statistically decisive proof.

See [docs/LIMITATIONS.md](docs/LIMITATIONS.md) for full details.

## Security Considerations

- Keep `.env`, API keys, local databases (`var/`), and evaluation-only answer files out of Git (enforced by `.gitignore`).
- The server restricts `Host` headers via `VAIDH_ALLOWED_HOSTS` and returns `401` when `X-Actor` is missing.
- All document text and model outputs are treated as untrusted; SQL queries are parameterized and scoped by actor rights.
- A client representative cannot forge internal/court notices, and cross-matter document overwrites are rejected in both API and store layers.

See [docs/SECURITY_REVIEW.md](docs/SECURITY_REVIEW.md) for the complete review, resolved findings, and remaining risks.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `"offline rules"` or `"degraded"` in an answer | A model server is unreachable. Check `http://127.0.0.1:8000/health` and `.env`. |
| Model server exits unexpectedly | Out of memory. Keep `--cache-ram 0` on `llama-server`. |
| `"Failed to initialize samplers"` in `llama.cpp` | Remove `--reasoning-format none` from the `llama-server` command. |
| Very slow answers | Keep `VAIDH_LLM_LOCAL_PARALLEL=1` so local models do not contend on CPU. |
| `The model server did not answer` (503) | Start the model server, or set `VAIDH_LLM_PROVIDER=mock` for the offline rules. |
| `This version is already on file with different text` (409) | Send the changed text as a new version. |
| Command times out during another run | Run one job at a time. |
| `"research library is not built yet"` | Place the dataset under `data/` and run `vaidh ingest`. |
| `"Invalid host header"` | Open the app via `127.0.0.1` or `localhost`. |
| `"Send an X-Actor header"` | Include `-H "X-Actor: arjun"` on API calls. |
| Need a clean local state | Delete `var/`, then run `vaidh ingest`. |

## Documentation Index

| Document | Purpose |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Six detailed diagrams following the real code |
| [docs/ASSIGNMENT_MAPPING.md](docs/ASSIGNMENT_MAPPING.md) | Where each assignment requirement is implemented |
| [docs/RESULTS.md](docs/RESULTS.md) | Measured experiments, including failed hypotheses and invalid runs |
| [docs/CLAIM_CHECKER.md](docs/CLAIM_CHECKER.md) | The claim checker: before and after on 72 unseen claims |
| [docs/CLAIM_LABEL_REVIEW.md](docs/CLAIM_LABEL_REVIEW.md) | The 108 labelled claims, for a person to check |
| [docs/SECURITY_REVIEW.md](docs/SECURITY_REVIEW.md) | Trust boundaries, resolved vulnerabilities, and remaining risks |
| [docs/ENGINEERING_AUDIT.md](docs/ENGINEERING_AUDIT.md) | Audit of 26 December 2026: what was tested and found |
| [docs/BUG_REPORT.md](docs/BUG_REPORT.md) | The 33 bugs found, their causes and fixes |
| [docs/SECURITY_AUDIT.md](docs/SECURITY_AUDIT.md) | Security findings of the audit |
| [docs/PERFORMANCE_REPORT.md](docs/PERFORMANCE_REPORT.md) | Load measurements before and after the fixes |
| [docs/TEST_COVERAGE.md](docs/TEST_COVERAGE.md) | What the tests cover, and what they cannot show |
| [docs/REGRESSION_TESTS.md](docs/REGRESSION_TESTS.md) | Tests added for each bug |
| [docs/RELEASE_READINESS.md](docs/RELEASE_READINESS.md) | Release checklist |
| [docs/FRONTEND_REDESIGN_NOTES.md](docs/FRONTEND_REDESIGN_NOTES.md) | What changed in the web page and why |
| [docs/FRONTEND_TEST_REPORT.md](docs/FRONTEND_TEST_REPORT.md) | Browser, accessibility and performance results |
| [docs/FRONTEND_BUG_REPORT.md](docs/FRONTEND_BUG_REPORT.md) | The 18 web page defects and their tests |
| [docs/EVALUATOR_SCORECARD.md](docs/EVALUATOR_SCORECARD.md) | Self-assessed score and remaining weaknesses |
| [docs/DESIGN_SYSTEM.md](docs/DESIGN_SYSTEM.md) | Colours, type, components and rules |
| [docs/LIMITATIONS.md](docs/LIMITATIONS.md) | Honest application, model, and evaluation limits |
| [docs/TECHNICAL_DECISIONS.md](docs/TECHNICAL_DECISIONS.md) | Engineering choices, trade-offs, and assumptions |
| [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) | Guide for recording the demo video |
| [docs/LEARNING_GUIDE.md](docs/LEARNING_GUIDE.md) | Code walkthrough from first principles |
| [docs/VIVA_GUIDE.md](docs/VIVA_GUIDE.md) | Twenty likely viva/review questions |
| [docs/HANDWRITTEN_REPORT_GUIDE.md](docs/HANDWRITTEN_REPORT_GUIDE.md) | Notes for the handwritten report |
| [PROGRESS.md](PROGRESS.md) | Chronological development and verification log |

## AI Assistance Disclosure

- The codebase, tests, experiment labels, and documentation were developed with **Claude Code (Anthropic)** from the assignment brief and author prompts.
- Repository hygiene updates, `.gitignore` hardening, CI workflow, and README structuring for GitHub release were assisted by **Antigravity**.
- The handwritten report and recorded demonstration video are the author's own work.

## Acknowledgements

- **Models:** Qwen3 (Alibaba Cloud, Apache 2.0) and optional local Llama models via Ollama.
- **Inference runtime:** [llama.cpp](https://github.com/ggml-org/llama.cpp) (MIT).
- **Libraries:** FastAPI, Uvicorn, Pydantic, HTTPX, NumPy, PyMuPDF, PyYAML, pytest.
- **Dataset & precomputed vectors:** supplied with the assignment (vectors generated with `BAAI/bge-m3`).
- **Web page:** designed with Claude Code and the [Taste Skill](https://github.com/Leonxlnx/taste-skill). The typefaces are STIX Two Text, Public Sans and IBM Plex Mono (SIL Open Font License, in `src/vaidh/api/static/fonts/`). Photographs are by Carol M. Highsmith, Library of Congress, public domain.
