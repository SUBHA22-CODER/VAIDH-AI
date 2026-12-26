"""Command line. Uses the same application object as the UI."""
import argparse
import asyncio
import json
import sys
from pathlib import Path

from ..config import ROOT, get_settings
from ..llm.client import LLMError, ModelOutage


def show(x) -> None:
    print(json.dumps(x, indent=2, ensure_ascii=False, default=str))


def need_dataset(data: Path, part: str = "story/scenario.json") -> None:
    if not (data / part).exists():
        sys.exit(f"The assignment dataset was not found in {data}. Put it there, or set VAIDH_DATA_DIR to its folder.")


def load_app():
    from ..orchestrator.engine import Vaidh
    from ..workflows import story
    s = get_settings()
    need_dataset(s.data)
    if not s.corpus_db.exists():
        sys.exit("The research library is not built yet. Run: vaidh ingest")
    a = Vaidh(s)
    if not a.db.one("SELECT 1 x FROM matters LIMIT 1"):
        story.seed_workspace(a.db, story.load_fixture(s.data / "story"))
        a.db.set_state("ui_cursor", 0)
    return a


def cmd_ingest(a) -> int:
    from ..ingest import ingest_corpus
    s = get_settings()
    data = Path(a.data_dir) if a.data_dir else s.data
    need_dataset(data, "documents/judgments.jsonl")
    try:
        show(ingest_corpus(data, s.corpus_db))
    except PermissionError:
        sys.exit("The library file is in use. Close the VAIDH server, then run this again. The old library was kept.")
    return 0


def cmd_query(a) -> int:
    from ..workflows import story
    app, people = load_app(), story.actors()
    if a.actor not in people:
        sys.exit(f"Unknown person. Choose one of: {', '.join(people)}")
    who = people[a.actor]
    if a.matter_id:
        if a.matter_id not in who.allowed_matters:
            sys.exit(f"{who.name} has no access to matter {a.matter_id}.")
        who = who.model_copy(update={"allowed_matters": [a.matter_id]})
    r = asyncio.run(app.handle(a.question, who, orchestration=a.orchestration))
    if a.json:
        show(r.model_dump(mode="json"))
    else:
        print(r.answer)
        print(f"\nStatus {r.status}. {r.route.get('mode')}, {r.route.get('tier')}, {r.usage.model_calls} model calls, {r.usage.tool_calls} tool calls, {r.latency_ms / 1000:.1f}s. Trace: {r.request_id}")
    return 0 if r.status != "failed" else 1


def cmd_watch(a) -> int:
    from ..workflows.story import StoryRunner, load_fixture
    s = get_settings()
    need_dataset(s.data)
    if a.until and a.until not in (ids := [e["event_id"] for e in load_fixture(s.data / "story")["events"]]):
        sys.exit(f"Unknown event. Choose one from {ids[0]} to {ids[-1]}.")
    r = StoryRunner(Path(a.out or ROOT / "var/watch"), a.policy).run(until=a.until)
    print(f"\n{len(r['windows'])} observation windows, {r['restarts']} worker restart(s), {len(r['final_state']['effects'])} committed effect(s). Usage: {r['usage']}")
    return 0


def cmd_eval(a) -> int:
    from ..evaluation.runner import SUITES, run_suite
    if a.suite not in SUITES:
        sys.exit(f"Unknown suite. Choose one of: {', '.join(SUITES)}")
    r = asyncio.run(run_suite(load_app(), a.suite))
    show(r)
    return 0 if r["passed"] else 1


def cmd_optimize(a) -> int:
    from ..evaluation.runner import optimise_prompts
    r = asyncio.run(optimise_prompts(load_app(), a.prompt, a.rounds))
    show(r if a.json else {"prompt": r["prompt"], "final_version": r["final_version"], "rounds": [{k: x.get(k) for k in ("round", "version", "decision", "why", "content")} for x in r["rounds"]], "usage": r["usage"]})
    return 0


def cmd_benchmark(a) -> int:
    s, out = get_settings(), Path(a.output)
    need_dataset(s.data)
    if a.task == "common":
        from ..common.adapter import run_case
        cases = [c for c in json.loads((s.data / "common/cases.json").read_text(encoding="utf-8")) if not a.only or c["id"] in a.only]
        out.mkdir(parents=True, exist_ok=True)
        for c in cases:
            r = run_case(c, a.system, out / "runs")
            (out / f"{c['id']}.json").write_text(json.dumps(r, indent=1, ensure_ascii=False), encoding="utf-8")
            print(f"{c['id']}: {r['outcome']}, {r['usage']['model_calls']} model calls, {r['usage']['elapsed_seconds']}s")
    elif a.task == "research":
        app = load_app()
        from ..workflows import story
        who, rows = story.actors()["arjun"], []
        for line in (s.data / "research/questions.jsonl").read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            q = json.loads(line)
            qid = q.get("question_id") or q.get("id")
            if a.only and qid not in a.only:
                continue
            r = asyncio.run(app.handle(q["question"], who, extras={"research_question": q["question"]}))
            rows.append({"question_id": qid, **r.model_dump(mode="json")})
            print(f"{qid}: {r.status}, {len(r.claims)} checked claims")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    else:
        from ..workflows.story import StoryRunner
        StoryRunner(out, a.policy).run()
    print(f"Saved to {out}")
    return 0


def cmd_serve(a) -> int:
    import uvicorn

    from ..api.app import create_app
    need_dataset(get_settings().data)
    uvicorn.run(create_app(), host=a.host, port=a.port)
    return 0


def utf8_output() -> None:
    """A Windows console may not know every character in a judgment. Show a mark in its place, and do not stop."""
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="vaidh", description="Agentic application for a legal team")
    sub = p.add_subparsers(dest="cmd", required=True)
    def add(name, fn, h):
        q = sub.add_parser(name, help=h)
        q.set_defaults(fn=fn)
        return q
    add("ingest", cmd_ingest, "build the research library").add_argument("--data-dir")
    q = add("query", cmd_query, "ask one question")
    q.add_argument("question")
    q.add_argument("--matter-id")
    q.add_argument("--actor", default="arjun")
    q.add_argument("--orchestration", default="adaptive", choices=["adaptive", "single_agent", "fixed_sequential", "fixed_parallel"])
    q.add_argument("--json", action="store_true")
    q = add("watch", cmd_watch, "replay the story timeline with proactive review")
    q.add_argument("--policy", default="adaptive", choices=["reactive", "proactive", "adaptive"])
    q.add_argument("--until", help="stop after this event, for example E05")
    q.add_argument("--out")
    add("eval", cmd_eval, "run an evaluation suite").add_argument("--suite", default="smoke")
    q = add("optimize-prompts", cmd_optimize, "propose, test and promote or reject a prompt change")
    q.add_argument("--prompt", default="claim_verifier", choices=["claim_verifier"], help="the only instruction with labelled examples to test it on")
    q.add_argument("--rounds", type=int, default=2, choices=range(1, 11), metavar="1-10")
    q.add_argument("--json", action="store_true")
    q = add("benchmark", cmd_benchmark, "run the benchmark inputs")
    q.add_argument("--task", required=True, choices=["common", "research", "story"])
    q.add_argument("--output", required=True)
    q.add_argument("--system", default="proposed", choices=["baseline", "proposed"])
    q.add_argument("--policy", default="adaptive", choices=["reactive", "proactive", "adaptive"])
    q.add_argument("--only", nargs="*")
    q = add("serve", cmd_serve, "start the API and dashboard")
    q.add_argument("--host", default="127.0.0.1")
    q.add_argument("--port", type=int, default=8000)
    a = p.parse_args(argv)
    utf8_output()
    try:
        return a.fn(a)
    except (LLMError, ModelOutage) as e:
        print(f"The model server did not answer ({e}). Start it, check the addresses in .env, or set VAIDH_LLM_PROVIDER=mock.", file=sys.stderr)
        return 4


if __name__ == "__main__":
    sys.exit(main())
