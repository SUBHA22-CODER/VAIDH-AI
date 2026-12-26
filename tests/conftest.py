import json

import pytest

from vaidh.config import ROOT, Settings, get_settings
from vaidh.db.database import Database
from vaidh.orchestrator.engine import Vaidh
from vaidh.schemas.core import Actor
from vaidh.workflows import story

HAS_DATA = get_settings().data.exists() and get_settings().corpus_db.exists()
needs_data = pytest.mark.skipif(not HAS_DATA, reason="dataset not ingested; run `vaidh ingest`")


@pytest.fixture
def mock_settings(tmp_path):
    """No model server is needed: every model step uses its marked offline rule."""
    base = get_settings()
    return Settings(llm_provider="mock", llm_cache=False, data_dir=base.data, state_dir=tmp_path)


@pytest.fixture
def db(tmp_path):
    d = Database(tmp_path / "w.sqlite")
    yield d
    d.close()


@pytest.fixture
def lead():
    return Actor(actor_id="lead", name="Lead", org="X", allowed_matters=["M1"], may_approve=True, may_execute=True)


@pytest.fixture
def client_rep():
    return Actor(actor_id="rep", org="X", allowed_matters=["M1"], allowed_visibility=["matter_shared"])


@pytest.fixture
def other():
    return Actor(actor_id="other", org="X", allowed_matters=["M2"])


@pytest.fixture(scope="session")
def index():
    if not HAS_DATA:
        pytest.skip("dataset not ingested")
    from vaidh.investigation.index import ResearchIndex
    return ResearchIndex()


@pytest.fixture
def app(mock_settings, index, tmp_path):
    d = Database(tmp_path / "app.sqlite")
    story.seed_workspace(d, story.load_fixture(mock_settings.data / "story"))
    a = Vaidh(mock_settings, db=d, index=index)
    yield a
    a.db.close()


@pytest.fixture(scope="session")
def fx():
    if not HAS_DATA:
        pytest.skip("dataset not ingested")
    return story.load_fixture(get_settings().data / "story")


@pytest.fixture(scope="session")
def people():
    if not HAS_DATA:
        pytest.skip("dataset not ingested")
    return story.actors()


def doc(i="n1", v="v1", text="The hearing is on 4 May 2031.", matter="M1", vis="matter_shared", **kw):
    return {"document_id": i, "version": v, "org": "X", "matter": matter, "visibility": vis, "text": text, **kw}


CUSTOM = json.loads((ROOT / "experiments/cases_custom.json").read_text(encoding="utf-8"))
