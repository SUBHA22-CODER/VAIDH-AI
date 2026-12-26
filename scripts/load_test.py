"""Measure a running VAIDH server: latency, throughput, errors, memory, CPU and open files. Standard library and httpx only.

    python scripts/load_test.py --url http://127.0.0.1:8000 --pid <server process id> --out load.json

It adds requests and test documents to that server's workspace, so start the server with its own VAIDH_STATE_DIR.
"""
import argparse
import asyncio
import json
import os
import time
from pathlib import Path

import httpx


def process(pid: int | None) -> dict:
    """Linux only; elsewhere the resource columns stay empty."""
    if not pid or not Path(f"/proc/{pid}").exists():
        return {}
    status = Path(f"/proc/{pid}/status").read_text(encoding="utf-8")
    stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8").rsplit(")", 1)[1].split()
    return {"memory_mb": round(int(status.split("VmRSS:")[1].split()[0]) / 1024, 1), "open_files": len(os.listdir(f"/proc/{pid}/fd")), "cpu_s": (int(stat[11]) + int(stat[12])) / os.sysconf("SC_CLK_TCK")}


def percentile(xs: list[float], q: float) -> float:
    s = sorted(xs)
    return s[min(len(s) - 1, int(q * len(s)))]


async def measure(name: str, calls: int, users: int, send, pid) -> dict:
    took, bad, gate = [], [], asyncio.Semaphore(users)

    async def one(i):
        async with gate:
            t = time.perf_counter()
            try:
                r = await send(i)
                if r.status_code >= 400:
                    bad.append(r.status_code)
            except httpx.HTTPError as e:
                bad.append(type(e).__name__)
            took.append((time.perf_counter() - t) * 1000)
    before, t0 = process(pid), time.perf_counter()
    await asyncio.gather(*(one(i) for i in range(calls)))
    wall, after = time.perf_counter() - t0, process(pid)
    row = {"test": name, "calls": calls, "users": users, "mean_ms": round(sum(took) / len(took), 1), "median_ms": round(percentile(took, 0.5), 1), "p95_ms": round(percentile(took, 0.95), 1),
           "p99_ms": round(percentile(took, 0.99), 1) if calls >= 100 else None, "per_second": round(calls / wall, 1), "errors": len(bad), "error_kinds": sorted({str(b) for b in bad})}
    if after:
        row |= {"cpu_cores": round((after["cpu_s"] - before["cpu_s"]) / wall, 2), "memory_mb": after["memory_mb"], "open_files": after["open_files"]}
    print(row, flush=True)
    return row


async def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--url", default="http://127.0.0.1:8000")
    p.add_argument("--pid", type=int)
    p.add_argument("--out")
    a = p.parse_args()
    who, rows = {"X-Actor": "nisha"}, []
    async with httpx.AsyncClient(base_url=a.url, headers=who, timeout=120, trust_env=False) as c:
        def ask(q):
            return lambda i: c.post("/api/v1/query", json={"query": q})
        brief = "Prepare a brief on the disputed no-dues certificate with useful judgments and missing evidence."
        rows.append(await measure("short question", 100, 1, ask("What invoice amount does Aster claim?"), a.pid))
        rows.append(await measure("brief with research", 20, 1, ask(brief), a.pid))
        for users in (4, 16):
            rows.append(await measure("short question", 100, users, ask("What invoice amount does Aster claim?"), a.pid))
        rows.append(await measure("brief with research", 20, 4, ask(brief), a.pid))
        rows.append(await measure("read the matter page", 200, 8, lambda i: c.get("/api/v1/matters/A"), a.pid))
        rows.append(await measure("read memory", 200, 8, lambda i: c.get("/api/v1/memory"), a.pid))
        async def mixed(i):
            return await (c.post("/api/v1/query", json={"query": brief}) if i % 10 == 0 else c.get("/api/v1/approvals"))
        rows.append(await measure("reads while briefs run", 100, 8, mixed, a.pid))
        run = f"{time.time_ns()}"
        def paper(i, text, vis="matter_shared"):
            return {"document": {"document_id": f"load-{run}-{i}", "version": "v1", "org": "O1", "matter": "A", "visibility": vis, "text": text}}
        note = "The invoice is still being checked by the accounts team, and paragraph {n} of this letter adds nothing new to it. "
        for size in (10_000, 100_000, 190_000):
            text = "".join(note.format(n=n) for n in range(3000))[:size]
            rows.append(await measure(f"add a document of {size:,} characters", 3, 1, lambda i, t=text, z=size: c.post("/api/v1/matters/ingest-event", json=paper(f"{z}-{i}", t, "lawyer_private"), ), a.pid))
        rows.append(await measure("short question after the large documents", 30, 1, ask("What invoice amount does Aster claim?"), a.pid))
        rows.append(await measure("short question by a client, after them", 30, 1, lambda i: c.post("/api/v1/query", json={"query": "What invoice amount does Aster claim?"}, headers={"X-Actor": "meera"}), a.pid))
    if a.out:
        Path(a.out).write_text(json.dumps(rows, indent=1), encoding="utf-8")


if __name__ == "__main__":
    asyncio.run(main())
