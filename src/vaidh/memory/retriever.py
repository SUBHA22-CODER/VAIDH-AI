"""Rank permitted memories by relevance, authority, confidence and recency."""
from ..db.database import now
from ..investigation.index import stems
from ..policy import Gate
from ..schemas.memory import MemoryItem
from .store import MemoryStore

WEIGHTS = {"relevance": 0.55, "authority": 0.2, "confidence": 0.15, "recency": 0.1}


def recall(store: MemoryStore, gate: Gate, query: str, matter: str, k: int = 12, include_unconfirmed: bool = True) -> list[tuple[float, MemoryItem]]:
    q = stems(query)
    items = store.items(gate, matter, ("active", "unconfirmed") if include_unconfirmed else ("active",))
    out = []
    for i, m in enumerate(items):
        t = stems(m.key.replace("_", " ").replace(":", " ") + " " + m.content + " " + m.metadata.get("quote", ""))
        rel = len(q & t) / (len(q) ** 0.5 * max(1, len(t)) ** 0.5) if q else 0
        s = (WEIGHTS["relevance"] * min(1, rel * 2) + WEIGHTS["authority"] * m.authority / 5 + WEIGHTS["confidence"] * m.confidence
             + WEIGHTS["recency"] * (i + 1) / len(items))
        out.append((round(s * (0.6 if m.status == "unconfirmed" else 1), 4), m))
    out.sort(key=lambda x: -x[0])
    for _, m in out[:k]:
        store.db.run("UPDATE memories SET last_accessed_at=? WHERE id=?", (now(), m.id))
    return out[:k]
