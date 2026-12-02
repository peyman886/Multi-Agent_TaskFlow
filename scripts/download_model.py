"""Download a GGUF model from Hugging Face with parallel HTTP range requests (resumable).

Hugging Face's CDN throttles single connections on some networks, so the file is split into
chunks fetched concurrently and joined at the end.

    uv run python scripts/download_model.py unsloth/Qwen3.5-9B-GGUF Qwen3.5-9B-Q4_K_M.gguf
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
from pathlib import Path

import httpx

CHUNK = 64 * 1024 * 1024  # 64 MiB per range request


def _size(url: str) -> int:
    with httpx.Client(follow_redirects=True, timeout=60) as client:
        resp = client.head(url)
        resp.raise_for_status()
        return int(resp.headers["content-length"])


def _fetch(url: str, part: Path, start: int, end: int, retries: int = 8) -> None:
    expected = end - start + 1
    for attempt in range(retries):
        have = part.stat().st_size if part.exists() else 0
        if have >= expected:
            return
        headers = {"Range": f"bytes={start + have}-{end}"}
        try:
            with (
                httpx.Client(follow_redirects=True, timeout=120) as client,
                client.stream("GET", url, headers=headers) as r,
            ):
                r.raise_for_status()
                with part.open("ab") as fh:
                    for block in r.iter_bytes(1 << 20):
                        fh.write(block)
        except httpx.TransportError:  # timeouts and resets: resume from what is on disk
            if attempt == retries - 1:
                raise


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("repo")
    ap.add_argument("filename")
    ap.add_argument("--out", default="models")
    ap.add_argument("--workers", type=int, default=12)
    args = ap.parse_args()

    url = f"https://huggingface.co/{args.repo}/resolve/main/{args.filename}"
    out_dir = Path(args.out)
    parts_dir = out_dir / f".{args.filename}.parts"
    parts_dir.mkdir(parents=True, exist_ok=True)
    total = _size(url)
    ranges = [(i, s, min(s + CHUNK, total) - 1) for i, s in enumerate(range(0, total, CHUNK))]
    print(f"{args.filename}: {total / 2**30:.2f} GiB in {len(ranges)} chunks, {args.workers} workers")

    with cf.ThreadPoolExecutor(args.workers) as pool:
        futures = {pool.submit(_fetch, url, parts_dir / f"{i:05d}", s, e): i for i, s, e in ranges}
        for done, fut in enumerate(cf.as_completed(futures), start=1):
            fut.result()
            print(f"  chunk {futures[fut]:>4} ok ({done}/{len(ranges)})", flush=True)

    target = out_dir / args.filename
    with target.open("wb") as fh:
        for i, _, _ in ranges:
            fh.write((parts_dir / f"{i:05d}").read_bytes())
    assert target.stat().st_size == total, "size mismatch"
    for p in parts_dir.iterdir():
        p.unlink()
    parts_dir.rmdir()
    print(f"done -> {target}")


if __name__ == "__main__":
    main()
