import json
from pathlib import Path

import pytest

SEED = Path(__file__).resolve().parents[1] / "app" / "seed"


@pytest.fixture
def services():
    return json.loads((SEED / "pricelist.json").read_text(encoding="utf-8"))
