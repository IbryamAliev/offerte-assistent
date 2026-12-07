"""The price engine. The same vectors also run against the browser copy (test_engine_js.py)."""
import json
from decimal import Decimal
from pathlib import Path

import pytest

from app.engine import compute, parse_decimal

VECTORS = json.loads((Path(__file__).parent / "vectors.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("text,expected", VECTORS["parse_decimal"])
def test_parse_decimal(text, expected):
    result = parse_decimal(text)
    assert result == (None if expected is None else Decimal(expected))


@pytest.mark.parametrize("case", VECTORS["compute"], ids=lambda c: c["name"])
def test_compute(case):
    result = compute(case["draft"], VECTORS["services"])
    assert [line["amount"] for line in result["lines"]] == case["amounts"]
    assert result["totals"] == case["totals"]
    assert result["blockers"] == case["blockers"]
    assert [q["text"] for q in result["questions"]] == case["questions"]
    assert result["ready"] is case["ready"]


def test_parse_decimal_refuses_floats():
    with pytest.raises(TypeError):
        parse_decimal(22.5)
