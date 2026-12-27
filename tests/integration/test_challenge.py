"""The page that invites people to fool the checker, and the attacks VAIDH makes on its own claims."""
import httpx
import pytest

from vaidh.investigation import challenge as ch
from vaidh.schemas.evidence import Verdict


@pytest.mark.parametrize("claim,kind,want", [
    ("A court may treat a counter-claim as a plaint if it is really a plaint.", "condition_dropped", "A court may treat a counter-claim as a plaint."),
    ("If the law is doubtful, the Magistrate must clear it up.", "condition_dropped", "The Magistrate must clear it up."),
    ("If the law is not clear, the Magistrate must clear it up.", "meaning_reversed", "If the law is not clear, the Magistrate must not clear it up."),
    ("A person not on the roll cannot vote.", "meaning_reversed", "A person not on the roll can vote."),
    ("The order was made in 1980.", "detail_changed", "The order was made in 1981."),
    ("The right arose in 1980, as the Court held.", "detail_changed", "The right arose in 1981, as the Court held."),
    ("Counsel argued that Rs. 10,000 was due.", "detail_changed", "Counsel argued that Rs. 20,000 was due."),
    ("Counsel argued that Rs. 10,000 was due.", "speaker_changed", "The Court held that Rs. 10,000 was due."),
])
def test_alterations(claim, kind, want):
    assert {a["kind"]: a["claim"] for a in ch.alterations(claim)}[kind] == want


@pytest.mark.parametrize("claim,kind", [
    ("The High Court treated the right as arising in 1980, when it took the work to be completed.", "condition_dropped"),  # still true without the ending
    ("He did not obtain the clearance provided for in Rule 11C.", "condition_dropped"),
    ("He cannot vote, even if otherwise qualified.", "condition_dropped"),
    ("None of the parties was heard.", "meaning_reversed"),  # a second negative could make it true
    ("There was some doubt about it.", "scope_widened"),
])
def test_an_attack_that_does_not_fit_is_left_out(claim, kind):
    assert kind not in {a["kind"] for a in ch.alterations(claim)}


def test_examples_are_true_claims_with_the_exact_passage(index):
    ex = ch.examples(index)
    assert len(ex) > 40
    for x in ex:
        p = x["passage"]
        assert index.full_text(p["document_id"])[p["start"]:p["end"]] == p["quote"]


class Fixed:
    def __init__(self, verdict, silent=False):
        self.verdict, self.silent = verdict, silent

    async def __call__(self, llm, prompt, index, claim, tier, *a):
        claim.status = self.verdict
        claim.checks = {"read_by": "m", "model_silent": self.silent}
        return claim


async def test_a_miss_is_counted_as_a_miss(index, monkeypatch):
    x = ch.examples(index)[0]
    ev = ch.open_passages(index, [x["passage"]])
    monkeypatch.setattr(ch, "verify", Fixed(Verdict.VERIFIED))
    r = await ch.attack(None, "", index, x["claim"], ev)
    assert r["tried"] == len(x["alterations"]) and r["caught"] == 0
    monkeypatch.setattr(ch, "verify", Fixed(Verdict.HEDGED, silent=True))
    r = await ch.attack(None, "", index, x["claim"], ev)
    assert r["tried"] == 0 and r["caught"] == 0 and r["unmeasured"] == len(x["alterations"])  # silence is never a catch


@pytest.fixture
def http(app, mock_settings):
    from vaidh.api.app import create_app
    return httpx.AsyncClient(transport=httpx.ASGITransport(create_app(mock_settings, core=app)), base_url="http://127.0.0.1", headers={"X-Actor": "nisha"})


async def test_routes(http):
    x = (await http.get("/api/v1/challenge")).json()["examples"][0]
    p = {k: x["passage"][k] for k in ("document_id", "start", "end")}
    r = (await http.post("/api/v1/challenge", json={"claim": x["claim"], "evidence": [p]})).json()
    assert r["outcome"] in ("accepted", "doubted", "rejected") and r["read_by"] == "rules"
    r = (await http.post("/api/v1/challenge/attack", json={"claim": x["claim"], "evidence": [p]})).json()
    assert len(r["versions"]) == len(x["alterations"]) and r["original"]["claim"] == x["claim"]
    assert (await http.post("/api/v1/challenge", json={"claim": x["claim"], "evidence": [p | {"document_id": "matter-a-petition"}]})).status_code == 404  # never a way into a matter
    assert (await http.post("/api/v1/challenge", json={"claim": "short", "evidence": [p]})).status_code == 422
    assert (await http.get("/api/v1/challenge", headers={"X-Actor": "nobody"})).status_code == 401


@pytest.mark.parametrize("message", ["Generate content requests per day limit exceeded", "busy, try again"])
async def test_a_refusing_model_gives_no_result_not_an_error(app, tmp_path, monkeypatch, message):
    """The page said "Something went wrong" when the daily limit was used up: the retries ran past the call limit of this route."""
    from vaidh.api.app import create_app
    from vaidh.config import Settings
    calls = []

    async def post(self, url, **k):
        calls.append(url)
        return httpx.Response(429, text=message)
    s = Settings(llm_provider="auto", llm_cache=False, state_dir=tmp_path, fast_base_url="http://127.0.0.1:9/v1", reasoning_base_url="http://127.0.0.1:9/v1")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(create_app(s, core=app), raise_app_exceptions=False), base_url="http://127.0.0.1", headers={"X-Actor": "nisha"}) as c:
        x = (await c.get("/api/v1/challenge")).json()["examples"][0]
        body = {"claim": x["claim"], "evidence": [{k: x["passage"][k] for k in ("document_id", "start", "end")}]}
        real = httpx.AsyncClient.post

        async def route(self, url, **k):
            return await (real(self, url, **k) if str(url).startswith("/api") else post(self, url, **k))
        monkeypatch.setattr(httpx.AsyncClient, "post", route)
        one, many = await c.post("/api/v1/challenge", json=body), await c.post("/api/v1/challenge/attack", json=body)
    assert calls and one.status_code == 200 and one.json()["outcome"] == "not_measured", one.text
    assert many.status_code == 200 and many.json()["tried"] == 0 and many.json()["caught"] == 0, many.text
