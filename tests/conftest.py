import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))      # run tests without installing the package


@pytest.fixture(scope="session")
def scenarios():
    out = {}
    for p in sorted((ROOT / "data" / "scenarios").glob("*.json")):
        with open(p, "r", encoding="utf-8") as f:
            out[p.stem] = json.load(f)
    return out
