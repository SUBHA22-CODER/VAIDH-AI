"""Assemble a prompt context inside a hard token budget.

Order: constraints, then decisive facts with their qualification attached, then lessons, then history newest first.
A fact and its qualification are one unit: they are kept or dropped together, so shortening cannot turn
"Horizon says it paid" into "it was paid".
"""
from ..llm.models import estimate_tokens
from ..schemas.core import Actor
from ..schemas.memory import ContextPack, MemoryItem


def render_fact(m: MemoryItem) -> str:
    src = f"{m.source_doc_id}:{m.source_version}" if m.source_doc_id else "saved record"
    who = m.metadata.get("party")
    tag = {"assertion": f"asserted by {who or 'a party'}, not established", "court": "court source", "commitment": "commitment, not an approval"}.get(m.metadata.get("nature"), "")
    if m.status == "unconfirmed":
        tag = "UNCONFIRMED, do not rely on it"
    more = "".join(f", {v}" for k in ("time", "location") if (v := m.metadata.get(k)))
    return f"- {m.key}: {m.content}{more}" + (f" ({tag})" if tag else "") + f" [{src}]"


def build_context(actor: Actor, matter: str, ranked: list[tuple[float, MemoryItem]], budget: int, lessons: list[str] | None = None,
                  history: list[str] | None = None, extra: list[str] | None = None) -> ContextPack:
    head = [f"Matter {matter}. Reader: {actor.actor_id}. Use only the facts below; party statements are assertions."]
    blocks: list[tuple[str, str]] = [("constraint", h) for h in head]
    blocks += [("extra", e) for e in extra or []]
    blocks += [(m.id, render_fact(m)) for _, m in ranked]
    blocks += [("lesson", f"- Lesson: {x}") for x in lessons or []]
    blocks += [("history", f"- Earlier: {x}") for x in reversed(history or [])]
    used, inc, drop, lines = 0, [], [], []
    for bid, text in blocks:
        t = estimate_tokens(text)
        if used + t <= budget or bid == "constraint":
            used += t
            inc.append(bid)
            lines.append(text)
        else:
            drop.append(bid)
    return ContextPack(text="\n".join(lines), tokens=used, original_tokens=sum(estimate_tokens(b[1]) for b in blocks), included=inc, dropped=drop)
