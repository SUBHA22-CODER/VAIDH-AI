"""The web page in a real browser, against the real API with offline rules. BUG numbers are those of docs/FRONTEND_BUG_REPORT.md."""
import re

import pytest

pytest.importorskip("playwright")
from playwright.sync_api import expect  # noqa: E402

PAGES = ["overview", "matter", "research", "runs", "decisions", "memory", "challenge", "evaluation", "system"]
BRIEF = "Prepare a brief on the disputed no-dues certificate with useful judgments and missing evidence."


def play(server, n):
    for _ in range(n):
        server.post("/api/v1/story/next").raise_for_status()


def ask(page, text):
    page.fill("#q", text)
    page.click("#ask-btn")
    expect(page.locator("#answer .answer")).to_be_visible(timeout=20_000)  # a full brief, sometimes on a busy computer


@pytest.mark.parametrize("width", [1440, 1366, 768, 390, 360])
def test_no_page_is_wider_than_the_screen(visit, server, width):
    play(server, 9)
    page = visit(width=width)
    for name in PAGES:
        page.goto(f"/#{name}")
        expect(page.locator(f'[data-page="{name}"]')).to_be_visible()
        expect(page.locator(f'[data-page="{name}"] .skeleton')).to_have_count(0, timeout=10_000)
        assert page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 0, name


def test_empty_workspace_says_what_to_do(visit):
    page = visit("#overview")
    expect(page.locator("#ov-attention")).to_contain_text("Ask the first question")
    page.goto("/#runs")
    expect(page.locator("#run")).to_contain_text("No runs yet")
    page.goto("/#evaluation")
    expect(page.locator("#eval-runs")).to_contain_text("No checks have been run")


def test_research_shows_exact_words_beside_each_finding(visit, server):
    page = visit("#research")
    ask(page, BRIEF)
    request = page.url.split("/")[-1]
    claims = server.get(f"/api/v1/traces/{request}").json()["response"]["claims"]
    assert claims and page.locator(".claim").count() == len(claims)
    shown = " ".join(page.locator(".claim mark").all_inner_texts())
    for c in claims:
        for e in c["evidence"]:
            assert " ".join(e["quote"].split()) in shown
    page.reload()  # BUG-F02: the answer has an address, so a reload keeps it
    expect(page.locator(".claim").first).to_be_visible()


def test_plain_request_is_not_called_a_proposition(visit):  # BUG-F07
    page = visit("#research")
    ask(page, BRIEF)
    expect(page.locator("#answer")).not_to_contain_text("Tested proposition: Prepare")


def test_back_button_returns_to_the_last_page(visit):  # BUG-F01
    page = visit("#overview")
    page.click("nav >> text=Memory")
    page.click("nav >> text=Decisions")
    page.go_back()
    expect(page.locator('[data-page="memory"]')).to_be_visible()


def test_old_links_still_open(visit):
    page = visit("#decide")
    expect(page.locator('[data-page="decisions"]')).to_be_visible()


def test_empty_question_is_explained(visit):  # BUG-F03
    page = visit("#research")
    page.click("#ask-btn")
    expect(page.locator("#q-help")).to_contain_text("Type a question first")
    expect(page.locator("#q")).to_have_attribute("aria-invalid", "true")
    expect(page.locator("#q")).to_be_focused()


def test_model_call_limit_is_sent(visit):  # BUG-F04
    page = visit("#research")
    page.fill("#q", "What invoice amount does Aster claim?")
    with page.expect_request("**/api/v1/query") as sent:
        page.click("#ask-btn")
    assert sent.value.post_data_json["max_model_calls"] == 40
    expect(page.locator("#answer .answer")).to_be_visible()


def test_double_click_asks_once(visit, server):
    page = visit("#research")
    page.fill("#q", "What invoice amount does Aster claim?")
    page.dblclick("#ask-btn")
    expect(page.locator("#answer .answer")).to_be_visible()
    assert len(server.get("/api/v1/requests").json()) == 1


def test_run_shows_the_recorded_plan_and_every_step(visit, server):
    page = visit("#research")
    ask(page, BRIEF)
    page.click("text=See how it ran")
    trace = server.get(f"/api/v1/traces/{page.url.split('/')[-1]}").json()
    expect(page.locator(".node:not(.end)")).to_have_count(len(trace["response"]["plan"]))
    expect(page.locator(".step-row")).to_have_count(len(trace["steps"]))
    expect(page.locator(".graph path").first).to_be_attached()


def test_approval_is_saved_once_and_audited(visit, server):
    play(server, 2)
    page = visit("#decisions")
    card = page.locator(".slip.waiting").first
    name = card.locator("h3").inner_text()
    card.get_by_label("Note for the record").fill("Checked against the meeting")
    card.get_by_role("button", name="Approve").dblclick()
    expect(page.locator("#audit")).to_contain_text(f"Saved once: {name}")
    expect(page.locator("#audit")).to_contain_text("Checked against the meeting")
    assert sum(1 for a in server.get("/api/v1/approvals").json() if a["receipt"]) == 1
    page.reload()
    expect(page.locator(".slip.saved h3")).to_have_text(name)


def test_only_the_lead_can_decide_or_forget(visit, server):
    play(server, 2)
    page = visit("#decisions", actor="arjun")
    expect(page.locator(".slip.waiting").first).to_contain_text("Waiting for the lead lawyer")
    expect(page.get_by_role("button", name="Approve")).to_have_count(0)
    page.goto("/#memory")
    expect(page.locator(".fact").first).to_be_visible()
    expect(page.get_by_role("button", name=re.compile("Forget"))).to_have_count(0)


def test_forgetting_asks_first(visit, server):
    play(server, 1)
    page = visit("#memory")
    button = page.get_by_role("button", name="Forget Invoice amount").first
    expect(button).to_be_visible()
    before = page.locator(".fact").count()
    button.click()
    page.keyboard.press("Escape")
    expect(page.locator(".fact")).to_have_count(before)
    button.click()
    page.click("#confirm-yes")
    expect(page.locator(".fact")).to_have_count(before - 1)


def test_document_form_checks_then_adds(visit, server):
    page = visit("#matter")
    page.click("#add-doc")
    page.click("#d-save")
    expect(page.locator("#doc-error")).to_contain_text("Give the document a name")
    page.fill("#d-id", "bank-statement")
    page.fill("#d-text", "The bank statement shows no transfer on 28 March 2026. <img src=x onerror=alert(1)>")
    page.click("#d-save")
    expect(page.locator("#doc-dialog")).to_be_hidden()
    expect(page.locator("#doc .text")).to_contain_text("<img src=x")  # text from a document is never read as markup
    page.click("#add-doc")
    page.fill("#d-id", "bank-statement")
    page.fill("#d-text", "Other words under the same version.")
    page.click("#d-save")
    expect(page.locator("#doc-error")).to_contain_text("already on file with different text")


def test_unknown_run_and_document_are_explained(visit):
    page = visit("#runs/REQ-nothing")
    expect(page.locator('[data-page="runs"] .problem')).to_contain_text("No such request")
    page.goto("/#matter/nothing")
    expect(page.locator("#doc .problem")).to_contain_text("no document named nothing")


def test_lost_server_is_reported_and_can_be_retried(visit):
    page = visit("#overview")
    page.route("**/api/**", lambda r: r.abort())
    page.click("nav >> text=Memory")
    expect(page.locator('[data-page="memory"] .problem')).to_contain_text("VAIDH did not answer")
    page.unroute("**/api/**")
    page.get_by_role("button", name="Try again").click()
    expect(page.locator('[data-page="memory"] .problem')).to_have_count(0)


def test_server_down_at_the_start_is_reported(visit):  # BUG-F05
    page = visit(before=lambda p: p.route("**/api/v1/actors", lambda r: r.abort()))
    expect(page.locator("#no-start")).to_contain_text("VAIDH did not answer")
    page.unroute("**/api/v1/actors")
    page.get_by_role("button", name="Try again").click()
    expect(page.locator("#hero-title")).to_contain_text("Aster Components")


def test_changing_person_clears_the_last_answer(visit):
    page = visit("#research")
    ask(page, "What invoice amount does Aster claim?")
    page.select_option("#actor", "farah")
    expect(page.locator("#matter-title")).to_contain_text("Malabar")
    expect(page.locator("#answer .answer")).to_have_count(0)


def test_menu_works_by_keyboard_on_a_phone(visit):
    page = visit(width=390)
    expect(page.locator("nav")).to_be_hidden()
    page.focus("#menu")
    page.keyboard.press("Enter")
    expect(page.locator("nav")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator("nav")).to_be_hidden()
    expect(page.locator("#menu")).to_be_focused()


def test_disabled_button_stays_readable(visit):  # BUG-F06
    page = visit("#research")
    page.evaluate("document.querySelector('#ask-btn').disabled = true")
    page.hover("#ask-btn", force=True)
    page.wait_for_timeout(300)  # the colour fades
    ink, ground = page.eval_on_selector("#ask-btn", "b => [getComputedStyle(b).color, getComputedStyle(b).backgroundColor]")
    assert ink == "rgb(84, 93, 104)" and ground == "rgb(235, 231, 220)"


def test_missing_photograph_leaves_the_text_readable(visit):
    page = visit(before=lambda p: p.route("**/images/*", lambda r: r.abort()))
    expect(page.locator(".hero .photo")).to_be_hidden()
    assert page.eval_on_selector(".hero", "h => getComputedStyle(h).backgroundColor") == "rgb(27, 40, 56)"


def test_quick_checks_show_measured_scores(visit, server):
    page = visit("#evaluation")
    page.click("#run-smoke")
    expect(page.locator("#eval-out .metric").first).to_be_visible(timeout=30_000)
    run = server.get("/api/v1/eval/runs").json()[0]
    assert page.locator("#eval-out .metric").count() == sum(len(m) for m in run["metrics"].values())


@pytest.mark.parametrize("link", ["#runs/%E0%A4%A", "#runs/%3Cscript%3E"])
def test_damaged_link_is_explained(visit, link):  # BUG-F09
    page = visit(link)
    expect(page.locator('[data-page="runs"] .problem')).to_contain_text("No such request")


@pytest.mark.parametrize("provider, words", [("auto", "Model not answering, rules stand in"), ("openai", "Model not answering")])
def test_model_status_says_what_will_happen(visit, provider, words):  # BUG-F10
    down = {"status": "degraded", "database": "ok", "judgments": 230, "query_encoder": "prf", "models": {"provider": provider, "FAST_LOCAL": {"model": "m", "ok": False}, "REASONING": {"model": "m", "ok": False}}}
    page = visit(before=lambda p: p.route("**/health", lambda r: r.fulfill(json=down)))
    expect(page.locator("#health")).to_have_text(words)


@pytest.mark.parametrize("width", [1440, 390])
@pytest.mark.parametrize("name", ["overview", "matter", "research", "memory"])
def test_page_does_not_jump_while_it_loads(visit, server, name, width):  # BUG-F11
    play(server, 3)
    watch = "window.shift = 0; new PerformanceObserver((l) => { for (const e of l.getEntries()) if (!e.hadRecentInput) shift += e.value; }).observe({ type: 'layout-shift', buffered: true })"
    page = visit(f"#{name}", width=width, before=lambda p: p.add_init_script(watch))
    expect(page.locator(".panel.loading")).to_have_count(0)
    page.wait_for_timeout(500)
    assert page.evaluate("shift") < 0.1


def test_reload_during_a_run_goes_back_to_it(visit, server):  # BUG-F12
    server.post("/api/v1/query", json={"query": "What invoice amount does Aster claim?"}).raise_for_status()
    done = {"now": False}

    def as_running(route):
        """The server's real records, shown as they were before the run ended."""
        r = route.fetch()
        body = r.json()
        if not done["now"]:
            (body[0] if isinstance(body, list) else body["request"])["status"] = "running"
            if isinstance(body, dict):
                body["response"] = None
        route.fulfill(response=r, json=body)

    def before(page):
        page.route("**/api/v1/requests*", as_running)
        page.route("**/api/v1/traces/*", as_running)
    page = visit("#research", before=before)
    expect(page.locator("#live .live")).to_contain_text("Running")
    done["now"] = True
    expect(page.locator("#answer .answer")).to_be_visible()
    expect(page.locator("#live .live")).to_have_count(0)


def test_investigation_opens_with_what_was_found(visit, server):  # BUG-F13
    page = visit("#research")
    ask(page, "Investigate whether a no-dues certificate always bars a later claim.")
    claims = server.get(f"/api/v1/traces/{page.url.split('/')[-1]}").json()["response"]["claims"]
    n = {side: sum(c["stance"] == side for c in claims) for side in ("supports", "opposes", "qualifies")}
    assert claims
    expect(page.locator("#answer")).not_to_contain_text("[verified")  # BUG-F17
    expect(page.locator(".outcome")).to_contain_text(f"{n['supports']} for, {n['opposes']} against, {n['qualifies']} on conditions and limits.")


def test_headings_are_not_hidden_by_the_masthead(visit):  # BUG-F14
    page = visit("#research")
    ask(page, BRIEF)
    page.get_by_role("button", name=re.compile(r"^Go to \d+ findings?$")).click()
    page.wait_for_timeout(300)
    assert page.evaluate("document.querySelector('#findings').getBoundingClientRect().top >= document.querySelector('.masthead').getBoundingClientRect().bottom")


def test_a_timeline_run_that_was_cut_short_gives_advice_that_works(visit):  # BUG-F15
    def cut_short(route):
        r = route.fetch()
        body = r.json()
        body["result"]["response"]["answer"] = "I stopped because the model-call budget 20 reached."
        route.fulfill(response=r, json=body)
    page = visit("#matter", before=lambda p: p.route("**/api/v1/story/next*", cut_short))
    page.click("#next")
    expect(page.locator("#story-out .problem")).to_contain_text("ask the same question in Research")
    expect(page.locator("#story-out .problem")).not_to_contain_text("under How to run it")


@pytest.mark.parametrize("width", [768, 390])
def test_photograph_is_dark_behind_text_that_crosses_it(visit, width):  # BUG-F16
    page = visit("#overview", width=width)
    shade = page.evaluate("getComputedStyle(document.querySelector('.hero'), '::after').background")
    assert "gradient" not in shade and "0.8" in shade


def test_short_answer_has_no_storage_names(visit):  # BUG-F18
    page = visit("#research", actor="farah")
    ask(page, "What invoice amount does Coastal claim?")
    expect(page.locator(".draft")).to_contain_text("Coastal, invoice amount: INR 480,000")
    expect(page.locator(".draft")).not_to_contain_text("invoice_amount")


def result(outcome, claim, **checks):
    return {"claim": claim, "outcome": outcome, "status": "x", "read_by": "model", "checks": {"numbers_ok": True, "model_verdict": "supported" if outcome == "accepted" else "insufficient", **checks}}


def test_challenge_page_changes_checks_and_keeps_score(visit):
    page = visit("#challenge")
    expect(page.locator("#ch-passage mark")).to_be_visible()
    true = page.input_value("#ch-claim")
    assert true and page.locator("#ch-passage mark").inner_text()
    page.click("#ch-ideas button >> nth=0")
    changed = page.input_value("#ch-claim")
    assert changed != true
    expect(page.locator("#ch-help")).to_contain_text("You changed the claim")
    page.route("**/api/v1/challenge", lambda r: r.fulfill(json=result("rejected", changed, change="condition_dropped", words_found=True, deciding_words="if it is", drops_condition=False)))
    page.click("#ch-check")
    out = page.locator("#ch-out")
    expect(out).to_contain_text("Not accepted")
    expect(out).to_contain_text("a condition was left out")
    expect(out).not_to_contain_text("spotted no missing condition")
    page.click("text=No, it was wrong")
    expect(page.locator("#ch-score")).to_have_text("You have judged 1 result. VAIDH was wrong in 1.")
    page.click("#ch-ideas >> text=Put the true claim back")
    assert page.input_value("#ch-claim") == true
    page.click("#ch-next")
    assert page.input_value("#ch-claim") != true
    page.fill("#ch-claim", "no")
    page.click("#ch-check")
    expect(page.locator("#ch-claim")).to_have_attribute("aria-invalid", "true")


def test_attack_score_counts_misses_and_silence_honestly(visit):
    page = visit("#challenge")
    v = [{"kind": "a", "label": "Reverse the meaning"} | result("rejected", "one"), {"kind": "b", "label": "Change a number"} | result("accepted", "two"), {"kind": "c", "label": "Say more"} | result("not_measured", "three", model_silent=True)]
    page.route("**/api/v1/challenge/attack", lambda r: r.fulfill(json={"original": result("accepted", "true"), "versions": v, "tried": 2, "caught": 1, "unmeasured": 1}))
    page.click("#ch-attack")
    out = page.locator("#ch-out")
    expect(out).to_contain_text("Caught 1 of 2 false versions.")
    expect(out).to_contain_text("1 version got no answer from the model and is not counted")
    expect(out).to_contain_text("Let through")


def test_a_real_finding_can_be_attacked(visit):
    page = visit("#research")
    ask(page, BRIEF)
    b = page.locator(".claim >> text=Attack this claim").first
    if not b.count():
        pytest.skip("the offline rules verified no finding")
    b.click()
    expect(page.locator(".claim .attack").first).to_be_visible(timeout=15_000)
