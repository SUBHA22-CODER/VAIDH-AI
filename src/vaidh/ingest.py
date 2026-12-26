"""Build the read-only research library from the permitted dataset files."""
import hashlib
import json
import os
from pathlib import Path

import numpy as np

from .db.database import Database, dumps

UNITS = ("metadata", "document_type", "ner", "citations", "rhetorical_roles", "extractive_summaries", "abstractive_summaries", "conclusions")


def _rows(p: Path):
    with p.open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


def _remove(p: Path) -> None:
    for suffix in ("", "-wal", "-shm"):
        Path(str(p) + suffix).unlink(missing_ok=True)


def ingest_corpus(data: Path, db_path: Path) -> dict:
    """Build beside the old library and swap at the end, so a failed or interrupted build leaves the old one in place."""
    new = Path(str(db_path) + ".building")
    _remove(new)
    try:
        rep = _build(data, new)
    except BaseException:
        _remove(new)
        raise
    for suffix in ("-wal", "-shm"):
        Path(str(db_path) + suffix).unlink(missing_ok=True)
    os.replace(new, db_path)
    return rep


def _build(data: Path, path: Path) -> dict:
    db = Database(path, "corpus.sql")
    try:
        return _fill(db, data)
    finally:
        db.close()


def _fill(db: Database, data: Path) -> dict:
    rep: dict = {"problems": []}
    with db.tx():
        text = {}
        for j in _rows(data / "documents/judgments.jsonl"):
            text[j["document_id"]] = j["text"]
            if hashlib.sha256(j["text"].encode()).hexdigest() != j["text_sha256"]:
                rep["problems"].append(f"hash mismatch {j['document_id']}")
            db.insert("judgments", {"document_id": j["document_id"], "family_id": j["case_family_id"], "title": j["title"],
                                    "decision_date": j["decision_date"], "citations": j.get("citations") or "", "bench": j.get("bench") or "",
                                    "text": j["text"], "sha256": j["text_sha256"]})
        roles: dict = {}
        for u in UNITS:
            for r in _rows(data / f"annotations/{u}.jsonl"):
                db.insert("annotations", {"unit_id": u, "document_id": r["document_id"], "source_version": r["source_version"],
                                          "sha256": r["source_text_sha256"], "data": dumps(r["data"])})
                if u == "rhetorical_roles":
                    roles |= {(r["document_id"], x["sentence_id"]): x["label"] for x in r["data"]}
        n = 0
        for r in _rows(data / "documents/sentences.jsonl"):
            d = r["document_id"]
            for s in r["sentences"]:
                if text[d][s["start"]:s["end"]] != s["text"]:
                    rep["problems"].append(f"offset mismatch {d}:{s['sentence_id']}")
                db.conn.execute("INSERT INTO sentences VALUES(?,?,?,?,?,?)", (d, s["sentence_id"], s["start"], s["end"], s["text"],
                                                                             roles.get((d, s["sentence_id"]), "NONE")))
                n += 1
        for r in _rows(data / "documents/source_mapping.jsonl"):
            db.insert("source_mapping", {"document_id": r["document_id"], "data": dumps(r)})
        rep |= {"judgments": len(text), "sentences": n, "units": len(UNITS)}
        for profile in ("plain", "metadata"):
            k = 0
            for i, c in enumerate(_rows(data / f"rag/{profile}/chunks.jsonl")):
                if c["row_index"] != i:
                    rep["problems"].append(f"row order {profile}:{i}")
                db.conn.execute("INSERT INTO chunks VALUES(?,?,?,?,?,?,?,?)", (profile, i, c["chunk_id"], c["document_id"], c["source_version"],
                                                                              c["source_start"], c["source_end"], c["text"]))
                db.conn.execute("INSERT INTO chunks_fts(body,profile,row_index) VALUES(?,?,?)", (c["embedding_text"], profile, i))
                k += 1
            shape = np.load(data / f"rag/{profile}/embeddings.npy", mmap_mode="r").shape
            if shape != (k, 1024):
                rep["problems"].append(f"embedding shape {profile} {shape}")
            rep[f"chunks_{profile}"] = k
        db.insert("ingest_report", {"report": dumps(rep)})
    return rep
