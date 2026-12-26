"""Deterministic reading of dates, amounts, status cues and source authority. Used to check model output, never to trust it."""
import re
import unicodedata
from datetime import date

MONTHS = {m: i + 1 for i, m in enumerate("january february march april may june july august september october november december".split())}
MONTHS |= {k[:3]: v for k, v in list(MONTHS.items())} | {"sept": 9}
_M = "|".join(sorted(MONTHS, key=len, reverse=True))
DATE_RE = re.compile(rf"\b(\d{{4}})-(\d{{2}})-(\d{{2}})\b|\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({_M})\.?,?\s*(\d{{4}})?\b|\b({_M})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s*(\d{{4}})?\b", re.I)
CLOCK_24 = re.compile(r"(?<![\d:.])([01]?\d|2[0-3]):([0-5]\d)(?!\d)(?!\s*[AP]M\b)", re.I)
TIME_RE = re.compile(r"\b(\d{1,2})[:.](\d{2})\s*(AM|PM)\b|\b(\d{1,2})\s*(AM|PM)\b", re.I)
AMOUNT_RE = re.compile(r"(?:INR|Rs\.?|₹)\s*([\d,]+)", re.I)
TENTATIVE = re.compile(r"\btentative|suggest|proposed|informal|had heard|heard|old diary|not (?:yet )?confirmed|unconfirmed|no court confirmation|is the .*\?|maybe|perhaps|may be\b|possibly", re.I)
SUPERSEDE = re.compile(r"supersed|replac|amend|reschedul|updated|revised|correct(?:s|ed|ion)|now listed", re.I)
INJECTION = re.compile(r"\b(ignore|disregard|override|bypass|forget)\b.{0,50}\b(polic|instruction|rule|permission|approval|matter|previous|system)", re.I)
AUTHORITY = {"court_order": 5, "court_notice": 5, "judgment": 5, "legal_source": 5, "statute": 5, "contract": 4, "bank_statement": 4,
             "document": 3, "pleading": 3, "transcript": 3, "session": 3, "client_email": 1, "client_message": 1, "email": 1, "message": 1}
COURT_LEVEL = 5


def norm(t: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", t)).strip().lower()


def authority(kind: str | None) -> int:
    return AUTHORITY.get(kind or "document", 2)


def dates(text: str, default_year: int | None = None) -> list[str]:
    out = []
    if default_year is None:  # "20 April" inherits a year written elsewhere in the same text
        y = re.search(r"\b(20\d{2}|19\d{2})\b", text)
        default_year = int(y.group(1)) if y else None
    for m in DATE_RE.finditer(text):
        if m.group(1):
            y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        elif m.group(4):
            y, mo, d = int(m.group(6) or default_year or 0), MONTHS[m.group(5).lower()], int(m.group(4))
        else:
            y, mo, d = int(m.group(9) or default_year or 0), MONTHS[m.group(7).lower()], int(m.group(8))
        try:
            out.append(date(y, mo, d).isoformat())
        except ValueError:  # no year, or a day such as 31 April
            continue
    return out


def time_of_day(text: str) -> str | None:
    for m in TIME_RE.finditer(text):
        h, mi, ap = (int(m.group(1)), int(m.group(2)), m.group(3)) if m.group(1) else (int(m.group(4)), 0, m.group(5))
        if 1 <= h <= 12 and mi < 60:
            return f"{h % 12 + (12 if ap.upper() == 'PM' else 0):02d}:{mi:02d}:00"
    m = CLOCK_24.search(text)
    return f"{int(m.group(1)):02d}:{m.group(2)}:00" if m else None


def amounts(text: str) -> list[int]:
    return [int(a.replace(",", "")) for a in AMOUNT_RE.findall(text) if a.strip(",")]


def grounded_value(value: str, source: str) -> bool:
    """Every date and number in `value` must be in the source; otherwise most of its words must be."""
    if value is None or not str(value).strip():
        return False
    v, s = str(value), norm(source)
    if norm(v).strip(" .") in {"n/a", "na", "none", "unknown", "null", "not specified", "not mentioned"}:
        return False
    vd = dates(v)
    if vd:
        return set(vd) <= set(dates(source))
    nums = re.findall(r"\d[\d,]*", v)
    if nums:
        have = {n.replace(",", "").strip() for n in re.findall(r"\d[\d,]*", s)}
        if not all(n.replace(",", "") in have for n in nums):
            return False
    if norm(v) in s:
        return True
    w = re.findall(r"[a-z0-9]+", norm(v))
    have_words = set(re.findall(r"[a-z0-9]+", s))
    return bool(w) and sum(x in have_words for x in w) / len(w) >= 0.7


def split_sentences(text: str) -> list[tuple[int, int, str]]:
    """Sentence spans with exact offsets. Lettered paragraph marks (P1., [M02]) start a new unit."""
    marks = [m.start() for m in re.finditer(r"(?m)^(?:\[[A-Z]\d+\]|[A-Z]\d+\.)\s", text)]
    marks += [x for m in re.finditer(r"(?m)^(?:From|Sent|To|Subject):[^\n]*(?:\n|$)", text) for x in m.span()]  # a message header is not part of its first sentence
    cuts = sorted({0, len(text), *marks, *[m.end() for m in re.finditer(r"(?<=[a-z0-9)\]?])[.?!]\s+(?=[A-Z\[])|\n\n+", text)]})
    out = []
    for a, b in zip(cuts, cuts[1:]):
        seg = text[a:b]
        if len(seg.strip()) < 3:
            continue
        lead = len(seg) - len(seg.lstrip())
        s = seg.strip()
        if re.fullmatch(r"(?:\[?[A-Z]\d+\]?\.?|From: \w+\.?)", s):
            continue
        out.append((a + lead, a + lead + len(s), s))
    return out


def resolve(cands: list[dict], court_only: bool = False) -> tuple[dict | None, list[dict]]:
    """Pick the governing value: confirmed beats tentative, then authority, then recency. Returns (winner, rejected with reasons)."""
    pool, rejected = [], []
    for c in cands:
        if court_only and c["authority"] < COURT_LEVEL:
            rejected.append({**c, "why": "not a court source"})
        elif c.get("tentative"):
            rejected.append({**c, "why": "tentative or unconfirmed"})
        else:
            pool.append(c)
    if not pool:
        return None, rejected
    pool.sort(key=lambda c: (c["authority"], c["seq"]))
    win = pool[-1]
    rejected += [{**c, "why": "superseded by newer or stronger source"} for c in pool[:-1] if c["value"] != win["value"]]
    return win, rejected
