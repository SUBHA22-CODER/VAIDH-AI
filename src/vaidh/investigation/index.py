"""Hybrid retrieval over the court library: saved dense vectors + FTS5 BM25, fused with RRF.

Hits come from a RAG profile (`rag_plain` / `rag_metadata`), but citable evidence is always resolved to
`clean_v1` sentences, because offsets do not transfer between source versions.
"""
import json
import re
from functools import lru_cache

import numpy as np

from ..config import Settings, get_settings
from ..db.database import Database
from ..schemas.evidence import EvidenceSpan

STOP = set("a an and any are as at be been being but by can could did do does for from had has have he her his how i if in into is it its may "
           "might more must no not of on or our shall she should so some such than that the their them then there these they this those to "
           "under up upon was we were what when where whether which who whom whose why will with would you your about against after all also "
           "always every necessarily matter case question".split())
ROLE_WEIGHT = {"RATIO": 1.35, "RPC": 1.0, "ANALYSIS": 1.2, "PRE_RELIED": 1.25, "PRE_NOT_RELIED": 1.0, "RLC": 0.85, "ISSUE": 0.85, "STA": 0.8,
               "ARG_PETITIONER": 0.65, "ARG_RESPONDENT": 0.65, "FAC": 0.75, "PREAMBLE": 0.2, "NONE": 0.7}


# Two directions of challenge. LIMITS: wording that denies a rule is absolute. HOLDS: wording that says when it does bite.
CUES = {
    "limits": re.compile(r"\bnot (?:be )?an? absolute|\bmerely\b|\bsolely\b|cannot be rejected|not barred|not (?:always|necessarily)|even (?:if|though|after)|\bhowever\b|\bunless\b|bald (?:plea|allegation)|not sufficient|distinguish", re.I),
    "holds": re.compile(r"voluntar|cannot thereafter|afterthought|will be bound|is bound|conclusive|reject the claim|no (?:arbitrable|substance)|able to establish|satisf(?:y|ied|ies)|rendered void|is under|not (?:valid|binding)|discharge of the contract", re.I),
}


def stem(w: str) -> str:
    for suf in ("ations", "ation", "ingly", "ments", "ment", "ness", "ings", "ing", "ied", "ies", "ive", "ly", "ed", "es", "s", "e", "y"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[: -len(suf)]
    return w


def terms(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP and len(w) > 1]


def stems(text: str) -> set[str]:
    return {stem(w) for w in terms(text)}


class QueryEncoder:
    """bge-m3 when its weights are available, otherwise pseudo-relevance feedback in the saved vector space.

    PRF: the centroid of the best BM25 chunks' own saved vectors is a valid point in the bge-m3 space, so no
    incompatible encoder is ever mixed with the saved matrix.
    """

    def __init__(self, s: Settings):
        self.s, self.model = s, None
        if s.encoder in ("auto", "bge-m3"):
            try:
                from sentence_transformers import SentenceTransformer
                cfg = json.loads((s.data / "rag/encoder.json").read_text(encoding="utf-8"))
                self.model = SentenceTransformer(cfg["model_id"], revision=cfg["compatible_query_encoder_revision"], device="cpu",
                                                 local_files_only=s.encoder == "auto")
            except Exception:
                if s.encoder == "bge-m3":
                    raise
        self.method = "bge-m3" if self.model else "prf"
        self.saved = {json.loads(line)["query"]: i for i, line in enumerate((s.data / "rag/query_examples.jsonl").read_text(encoding="utf-8").splitlines()) if line.strip()}
        self.saved_vec = np.load(s.data / "rag/query_embeddings.npy")

    def encode(self, q: str) -> np.ndarray | None:
        if q in self.saved:
            return self.saved_vec[self.saved[q]]
        if self.model:
            return self.model.encode(q, normalize_embeddings=True, convert_to_numpy=True)
        return None


class ResearchIndex:
    def __init__(self, settings: Settings | None = None):
        self.s = settings or get_settings()
        if not self.s.corpus_db.exists():
            raise FileNotFoundError("Research library not built. Run: vaidh ingest")
        self.db = Database(self.s.corpus_db, "corpus.sql")
        self.vec = {}
        for p in ("plain", "metadata"):
            m = np.load(self.s.data / f"rag/{p}/embeddings.npy")
            self.vec[p] = m / np.linalg.norm(m, axis=1, keepdims=True)
        self.encoder = QueryEncoder(self.s)
        self.titles = {r["document_id"]: r for r in self.db.all("SELECT document_id,title,decision_date,citations,family_id FROM judgments")}

    # -- chunk retrieval ------------------------------------------------------
    def _bm25(self, q: str, profile: str, k: int) -> list[int]:
        t = list(dict.fromkeys(terms(q)))[:24]
        if not t:
            return []
        match = " OR ".join(f'"{w}"' for w in t)
        return [r["row_index"] for r in self.db.all(
            "SELECT row_index FROM chunks_fts WHERE chunks_fts MATCH ? AND profile=? ORDER BY bm25(chunks_fts) LIMIT ?", (match, profile, k))]

    def search(self, query: str, profile: str = "metadata", k: int = 8, mode: str = "hybrid", year_from: int | None = None,
               year_to: int | None = None, documents: list[str] | None = None, per_doc: int = 2) -> list[dict]:
        pool = 60
        lex = self._bm25(query, profile, pool)
        dense: list[int] = []
        if mode != "lexical":
            v = self.encoder.encode(query)
            if v is None and lex:
                w = 1.0 / np.arange(1, min(5, len(lex)) + 1)
                v = (self.vec[profile][lex[:5]] * w[:, None]).sum(0)
            if v is not None:
                sims = self.vec[profile] @ (v / np.linalg.norm(v))
                dense = [int(i) for i in np.argsort(-sims)[:pool]]
        score: dict[int, float] = {}
        for ranking in ([lex] if mode == "lexical" else [dense] if mode == "dense" else [lex, dense]):
            for rank, i in enumerate(ranking):
                score[i] = score.get(i, 0) + 1 / (60 + rank)
        out, seen = [], {}
        for i in sorted(score, key=score.get, reverse=True):
            c = self.db.one("SELECT chunk_id,document_id,source_version,source_start,source_end,text FROM chunks WHERE profile=? AND row_index=?", (profile, i))
            j = self.titles[c["document_id"]]
            year = int(j["decision_date"][:4])
            if (year_from and year < year_from) or (year_to and year > year_to) or (documents and c["document_id"] not in documents):
                continue
            if not documents and seen.get(c["document_id"], 0) >= per_doc:  # one long judgment must not crowd out the rest
                continue
            seen[c["document_id"]] = seen.get(c["document_id"], 0) + 1
            out.append({**c, "title": j["title"], "decision_date": j["decision_date"], "score": round(score[i], 5), "profile": profile})
            if len(out) >= k:
                break
        return out

    # -- citable evidence -----------------------------------------------------
    @lru_cache(maxsize=256)
    def sentences(self, document_id: str) -> tuple:
        return tuple(self.db.all('SELECT sentence_id,start,"end",text,role FROM sentences WHERE document_id=? ORDER BY sentence_id', (document_id,)))

    @lru_cache(maxsize=256)
    def full_text(self, document_id: str) -> str | None:
        r = self.db.one("SELECT text FROM judgments WHERE document_id=?", (document_id,))
        return r["text"] if r else None

    def span(self, document_id: str, sentence: dict, score: float = 0.0) -> EvidenceSpan:
        j = self.titles[document_id]
        return EvidenceSpan(document_id=document_id, source_version="clean_v1", start=sentence["start"], end=sentence["end"], quote=sentence["text"],
                            title=j["title"], citation=(j["citations"] or "").split(",")[0].strip() or j["decision_date"], sentence_id=sentence["sentence_id"],
                            role=sentence["role"], score=round(score, 4))

    def passages(self, query: str, document_ids: list[str], k: int = 6, per_doc: int = 3, use_roles: bool = True, direction: str | None = None,
                 exclude: set | None = None) -> list[EvidenceSpan]:
        """Best clean_v1 sentences inside candidate judgments: rarity-weighted stem overlap x rhetorical role."""
        q = stems(query)
        cand, df = [], {}
        for d in document_ids:
            for s in self.sentences(d):
                if len(s["text"]) < 60 or exclude and (d, s["start"]) in exclude:
                    continue
                hit = q & stems(s["text"])
                for h in hit:
                    df[h] = df.get(h, 0) + 1
                if len(hit) >= 2 or (hit and len(q) <= 2):
                    cand.append((d, s, hit))
        n = len(cand) or 1
        scored = []
        for d, s, hit in cand:
            idf = sum(np.log(1 + n / df[h]) for h in hit)
            length = 1 / (1 + max(0, len(s["text"]) - 450) / 900)
            w = idf * length * (ROLE_WEIGHT.get(s["role"], 0.7) if use_roles else 1.0)
            if direction:
                w *= 1 + 0.6 * min(3, len(CUES[direction].findall(s["text"])))
            scored.append((w, d, s))
        scored.sort(key=lambda x: -x[0])
        if scored:  # a weak match is noise, not evidence
            scored = [x for x in scored if x[0] >= 0.35 * scored[0][0]]
        out, count = [], {}
        for sc, d, s in scored:
            if count.get(d, 0) >= per_doc:
                continue
            count[d] = count.get(d, 0) + 1
            out.append(self.span(d, s, float(sc)))
            if len(out) >= k:
                break
        return out

    def read(self, document_id: str, start: int, end: int, source_version: str = "clean_v1") -> dict | None:
        text = self.full_text(document_id) if source_version == "clean_v1" else None
        if text is None or not 0 <= start < end <= len(text):
            return None
        ss = [s for s in self.sentences(document_id) if s["start"] < end and s["end"] > start]
        return {"document_id": document_id, "title": self.titles[document_id]["title"], "text": text[start:end], "roles": sorted({s["role"] for s in ss}),
                "context_before": text[max(0, start - 300):start], "sentences": ss}

    def unit(self, unit_id: str, document_id: str) -> dict:
        r = self.db.one("SELECT * FROM annotations WHERE unit_id=? AND document_id=?", (unit_id, document_id))
        if not r:
            raise KeyError(f"no saved output for unit={unit_id} document={document_id}")
        return {"unit_id": unit_id, "document_id": document_id, "source_version": r["source_version"], "source_text_sha256": r["sha256"],
                "annotation_status": "model_generated", "data": json.loads(r["data"])}

    # -- citation graph -------------------------------------------------------
    def resolve_case(self, name: str) -> str | None:
        """Match a cited case name to a library record. Requires overlap on both parties to avoid false links."""
        generic = {"ltd", "limited", "co", "company", "and", "ors", "anr", "of", "the", "state", "union", "india", "pvt", "private", "corpn", "corporation", "others", "another", "ms", "vs", "v"}
        def sides(x: str):
            parts = re.split(r"\bv(?:s|ersus)?\b\.?", x.lower(), maxsplit=1)
            return [set(re.findall(r"[a-z]{3,}", p)) - generic for p in parts]
        a = sides(name)
        best, bs = None, 0
        for d, j in self.titles.items():
            b = sides(j["title"])
            if len(a) < 2 or len(b) < 2:
                continue
            o = [len(a[i] & b[i]) for i in (0, 1)]
            generic_ok = [not a[i] and not b[i] for i in (0, 1)]
            if all(o[i] or generic_ok[i] for i in (0, 1)) and sum(o) > bs:
                best, bs = d, sum(o)
        return best

    def cited(self, document_id: str) -> list[dict]:
        seen, out = set(), []
        for c in self.unit("citations", document_id)["data"]:
            name = c.get("case_name")
            if not name or name in seen:
                continue
            seen.add(name)
            target = self.resolve_case(name)
            out.append({"cited": name, "reporter": c.get("text"), "sentence_ids": c.get("evidence_ids", []),
                        "resolved_document_id": target if target != document_id else None, "in_library": bool(target)})
        return out
