"""Crew configurations (config/crews.yaml): the knobs an experiment varies."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from prcrew.settings import load_yaml

ROLES = ("triage", "localizer", "test_writer", "coder", "reviewer", "solo")


class CrewConfig(BaseModel):
    name: str
    description: str = ""
    topology: Literal["team", "solo"] = "team"
    use_graph: bool = True
    write_test: bool = True
    injection_defense: bool = True
    max_attempts: int = 4
    max_tool_steps: int = 10
    solo_max_steps: int = 30
    keep_tool_results: int = 4  # tool results kept verbatim in a ReAct loop; older ones are compacted
    recursion_limit: int = 60
    role_profiles: dict[str, str] = Field(default_factory=dict)

    def profile_for(self, role: str, default_profile: str) -> str:
        return self.role_profiles.get(role, default_profile)


class CrewCatalog:
    def __init__(self, crews: dict[str, CrewConfig]) -> None:
        self._crews = crews

    @classmethod
    def from_yaml(cls, path: Path) -> CrewCatalog:
        raw = load_yaml(path)
        defaults = raw.get("defaults", {})
        crews = {name: CrewConfig(name=name, **{**defaults, **(cfg or {})}) for name, cfg in raw["crews"].items()}
        return cls(crews)

    def get(self, name: str) -> CrewConfig:
        if name not in self._crews:
            raise KeyError(f"Unknown crew '{name}'. Known: {', '.join(sorted(self._crews))}")
        return self._crews[name]

    def names(self) -> list[str]:
        return sorted(self._crews)
