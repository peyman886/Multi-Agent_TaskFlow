"""LLM profiles and the single chat-model factory used by every agent (local or API)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Literal

from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from prcrew.settings import load_yaml


class Pricing(BaseModel):
    input: float = 0.0  # USD per 1M prompt tokens
    output: float = 0.0  # USD per 1M completion tokens

    def cost(self, prompt_tokens: int, completion_tokens: int) -> float:
        return (prompt_tokens * self.input + completion_tokens * self.output) / 1_000_000


class LLMProfile(BaseModel):
    """Where a model lives and how to talk to it. Loaded from `config/llm_profiles.yaml`."""

    name: str
    description: str = ""
    base_url: str
    api_key_env: str
    model: str
    local: bool = False
    context_window: int = 32768
    max_tokens: int = 4096
    temperature: float | None = 0.2
    timeout_s: float = 300
    structured_output: Literal["json_schema", "function_calling", "json_mode"] = "json_schema"
    extra_body: dict[str, Any] = Field(default_factory=dict)
    pricing: Pricing = Field(default_factory=Pricing)

    @property
    def api_key(self) -> str:
        key = os.environ.get(self.api_key_env, "")
        if not key:
            raise RuntimeError(f"Profile '{self.name}' needs the environment variable {self.api_key_env}.")
        return key


class ProfileCatalog:
    """Read-only registry of LLM profiles."""

    def __init__(self, profiles: dict[str, LLMProfile]) -> None:
        self._profiles = profiles

    @classmethod
    def from_yaml(cls, path: Path) -> ProfileCatalog:
        raw = load_yaml(path).get("profiles", {})
        return cls({name: LLMProfile(name=name, **cfg) for name, cfg in raw.items()})

    def get(self, name: str) -> LLMProfile:
        try:
            return self._profiles[name]
        except KeyError:
            known = ", ".join(sorted(self._profiles))
            raise KeyError(f"Unknown LLM profile '{name}'. Known profiles: {known}") from None

    def names(self) -> list[str]:
        return sorted(self._profiles)


def build_chat_model(profile: LLMProfile, *, seed: int | None = None) -> ChatOpenAI:
    """Create a LangChain chat model for any OpenAI-compatible endpoint described by `profile`."""
    kwargs: dict[str, Any] = {
        "model": profile.model,
        "base_url": profile.base_url,
        "api_key": profile.api_key,
        "max_tokens": profile.max_tokens,
        "timeout": profile.timeout_s,
        "max_retries": 3,
        "stream_usage": True,
    }
    if profile.temperature is not None:
        kwargs["temperature"] = profile.temperature
    if seed is not None and profile.local:
        kwargs["seed"] = seed
    extra_body = dict(profile.extra_body)
    if profile.local:
        # langchain-openai sends the cap as `max_completion_tokens`, which Ollama ignores: a small model in a
        # repetition loop then generates until the context is full. Local engines read `max_tokens`.
        extra_body.setdefault("max_tokens", profile.max_tokens)
    if extra_body:
        kwargs["extra_body"] = extra_body
    return ChatOpenAI(**kwargs)
