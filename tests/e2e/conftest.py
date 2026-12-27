"""A real server and a real browser. Skipped where Playwright or a Chromium browser is missing: pip install -e ".[e2e]" and `playwright install chromium`."""
import os
import threading
import time

import httpx
import pytest


@pytest.fixture(scope="session")
def site(tmp_path_factory, index):
    import uvicorn

    from vaidh.api.app import create_app
    from vaidh.config import Settings, get_settings
    from vaidh.db.database import Database
    from vaidh.orchestrator.engine import Vaidh
    state = tmp_path_factory.mktemp("e2e")
    s = Settings(llm_provider="mock", llm_cache=False, data_dir=get_settings().data, state_dir=state, fast_base_url="http://127.0.0.1:9/v1", reasoning_base_url="http://127.0.0.1:9/v1")
    server = uvicorn.Server(uvicorn.Config(create_app(s, core=Vaidh(s, db=Database(state / "workspace.sqlite"), index=index)), port=0, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
    server.should_exit = True
    thread.join(10)


@pytest.fixture(scope="session")
def browser():
    from playwright import sync_api
    with sync_api.sync_playwright() as p:
        for how in ({"channel": "chrome"}, {}):
            try:
                b = p.chromium.launch(**how)
                break
            except sync_api.Error:
                continue
        else:
            if os.environ.get("CI"):
                pytest.fail("no Chromium browser")
            pytest.skip("no Chromium browser; run `playwright install chromium`")
        yield b
        b.close()


@pytest.fixture
def server(site):
    """The API as Nisha, on a workspace that starts empty."""
    with httpx.Client(base_url=site, headers={"X-Actor": "nisha"}, timeout=60) as c:
        c.post("/api/v1/story/reset").raise_for_status()
        yield c


@pytest.fixture
def visit(browser, site, server):
    """visit("#research", actor="arjun", width=390) opens the page. A script error or console error fails the test unless it is expected."""
    contexts, errors = [], []

    def go(where="", actor="nisha", width=1440, before=None):
        c = browser.new_context(viewport={"width": width, "height": 900}, reduced_motion="reduce", base_url=site)
        c.add_init_script(f"localStorage.getItem('actor') || localStorage.setItem('actor', '{actor}')")
        contexts.append(c)
        page = c.new_page()
        page.set_default_timeout(10_000)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type in ("error", "warning") and "Failed to load resource" not in m.text else None)
        if before:
            before(page)
        page.goto("/" + where)
        page.wait_for_function("document.querySelector('.panel:not([hidden])') || document.querySelector('.problem')")
        return page
    yield go
    for c in contexts:
        c.close()
    assert not errors, errors
