from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def target_repo() -> Path:
    return ROOT / "target_repo"
