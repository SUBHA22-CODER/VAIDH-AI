"""Settings. Everything is overridable with VAIDH_* environment variables or .env."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="VAIDH_", env_file=ROOT / ".env", env_file_encoding="utf-8", extra="ignore")

    data_dir: Path = Path("data/VAIDH_Agentic_AI_Data_230")
    state_dir: Path = Path("var")

    llm_provider: str = "auto"  # auto | openai | mock
    fast_base_url: str = "http://127.0.0.1:11434/v1"
    fast_model: str = "qwen3:1.7b"
    reasoning_base_url: str = "http://127.0.0.1:11434/v1"
    reasoning_model: str = "qwen3:4b-instruct"
    llm_api_key: str = ""
    llm_timeout_s: float = 90.0
    llm_retries: int = 1
    llm_cache: bool = True
    llm_local_parallel: int = 1  # calls to models on this computer at the same time; raise it if there are cores to spare
    llm_strict: bool = False  # measured runs: never swap models, and stop if a model server is unreachable
    check_conditions: bool = False  # ask a second question about left-out conditions; off until it is measured on a real model
    temperature: float = 0.0
    seed: int = 7

    encoder: str = "auto"  # auto | bge-m3 | prf
    tool_timeout_s: float = 20.0
    tool_retries: int = 2
    max_model_calls: int = 20
    max_tool_calls: int = 40
    context_budget_tokens: int = 900
    allowed_hosts: str = "127.0.0.1,localhost"  # names the web server answers to

    def _abs(self, p: Path) -> Path:
        return p if p.is_absolute() else ROOT / p

    @property
    def data(self) -> Path:
        return self._abs(self.data_dir)

    @property
    def state(self) -> Path:
        p = self._abs(self.state_dir)
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def corpus_db(self) -> Path:
        return self.state / "corpus.sqlite"

    @property
    def workspace_db(self) -> Path:
        return self.state / "workspace.sqlite"


@lru_cache
def get_settings() -> Settings:
    return Settings()
