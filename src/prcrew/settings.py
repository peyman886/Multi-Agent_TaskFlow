"""Project paths, environment settings and YAML configuration loading."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Runtime settings read from the environment / `.env` (prefix-free names, see `.env.example`)."""

    model_config = SettingsConfigDict(env_file=PROJECT_ROOT / ".env", extra="ignore")

    crew_default_profile: str = "local-qwen35-9b"
    crew_max_usd_per_run: float = 0.50
    crew_max_usd_total: float = 10.0
    crew_max_tokens_per_run: int = 400_000
    crew_github_repo: str = "peyman886/Multi-Agent_TaskFlow"

    phoenix_collector_endpoint: str = "http://localhost:6006"
    phoenix_project_name: str = "pr-crew"
    crew_tracing: bool = True

    sandbox_image: str = "pr-crew-sandbox"
    sandbox_timeout_s: int = 180

    root: Path = Field(default=PROJECT_ROOT)

    # ------------------------------------------------------------------ derived paths
    @property
    def target_repo(self) -> Path:
        return self.root / "target_repo"

    @property
    def issues_dir(self) -> Path:
        return self.root / "issues"

    @property
    def hidden_tests_dir(self) -> Path:
        return self.root / "hidden_tests"

    @property
    def config_dir(self) -> Path:
        return self.root / "config"

    @property
    def runs_dir(self) -> Path:
        return self.root / "runs"

    @property
    def traces_dir(self) -> Path:
        return self.root / "traces"

    @property
    def web_data_dir(self) -> Path:
        return self.root / "web" / "data"


def load_yaml(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    # load_dotenv also exports the API keys so that profiles can read them from os.environ
    load_dotenv(PROJECT_ROOT / ".env", override=False)
    return Settings()
