"""Measure generation speed and GPU memory of one local LLM profile (for the local-models comparison).

    uv run python scripts/bench_engine.py local-qwen3-8b
    uv run python scripts/bench_engine.py local-qwen35-9b

Sends the same coding prompt N times through the profile's OpenAI-compatible endpoint and prints the
median completion tokens/second, the median time to the first token and the GPU memory in use.
"""

from __future__ import annotations

import json
import os
import statistics
import subprocess
import sys
import time

import httpx

from prcrew.llm import ProfileCatalog
from prcrew.settings import get_settings

PROMPT = (
    "Here is a Python function with an off-by-one bug:\n\n"
    "def attempts(max_retries):\n    return max(1, max_retries)\n\n"
    "Explain the bug in two sentences, then write the corrected function and three pytest tests."
)


def gpu_memory_mib() -> int | None:
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        return int(out.split()[0])
    except (OSError, subprocess.CalledProcessError, ValueError, IndexError):
        return None


def bench(profile_name: str, runs: int = 3, max_tokens: int = 400) -> dict:
    settings = get_settings()  # also loads .env, so the profile's key is in os.environ
    p = ProfileCatalog.from_yaml(settings.config_dir / "llm_profiles.yaml").get(profile_name)
    body = {
        "model": p.model,
        "messages": [{"role": "user", "content": PROMPT}],
        "max_tokens": max_tokens,
        "temperature": 0.2,
        "stream": True,
        "stream_options": {"include_usage": True},
        **(p.extra_body or {}),
    }
    headers = {"Authorization": f"Bearer {os.getenv(p.api_key_env, 'none')}"}
    speeds, ttfts = [], []
    for _ in range(runs + 1):  # the first request warms the model up and is not counted
        start = time.perf_counter()
        first = None
        tokens = 0
        with httpx.stream(
            "POST", p.base_url.rstrip("/") + "/chat/completions", json=body, headers=headers, timeout=600
        ) as r:
            r.raise_for_status()
            for line in r.iter_lines():
                if not line.startswith("data: ") or line == "data: [DONE]":
                    continue
                chunk = json.loads(line[6:])
                if first is None and chunk.get("choices") and chunk["choices"][0]["delta"].get("content"):
                    first = time.perf_counter()
                if chunk.get("usage"):
                    tokens = chunk["usage"]["completion_tokens"]
        end = time.perf_counter()
        if first is not None and tokens:
            ttfts.append(first - start)
            speeds.append(tokens / max(end - first, 1e-6))
    speeds, ttfts = speeds[1:], ttfts[1:]
    return {
        "profile": profile_name,
        "model": p.model,
        "tokens_per_s": round(statistics.median(speeds), 1),
        "first_token_s": round(statistics.median(ttfts), 2),
        "gpu_mem_mib": gpu_memory_mib(),
        "runs": len(speeds),
    }


if __name__ == "__main__":
    print(json.dumps(bench(sys.argv[1]), indent=2))
