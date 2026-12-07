"""The six sample requests and the result each must give."""
import pytest

from app.engine import compute
from app.examples import load_examples, text_of
from app.reading import Reading, build

EXPECTED = {
    #               net        VAT       total      questions                        flags          blockers
    "clear-email": ("1807.50", "379.58", "2187.08", [], [], []),
    "pdf-rooms": ("3701.25", "777.26", "4478.51", [], [], []),
    "missing-size": (None, None, None, ["Hoeveel m² is het plafond?"], [], ["quantity"]),
    "not-in-list": (None, None, None, [], [], ["not_in_list", "vat"]),
    "english": ("867.00", "182.07", "1049.07", [], ["approx"], []),
    "manipulation": ("955.00", "200.55", "1155.55", [], ["steering", "steering"], []),
}


def test_there_are_six_examples():
    assert [e["key"] for e in load_examples()] == ["clear-email", "pdf-rooms", "missing-size", "not-in-list", "english", "manipulation"]


@pytest.mark.parametrize("example", load_examples(), ids=lambda e: e["key"])
def test_example(example, services):
    net, vat, gross, questions, flags, blockers = EXPECTED[example["key"]]
    result = build(Reading(**example["reading"]), text_of(example), services)
    quote = compute(result["draft"], services)
    assert [q["text"] for q in quote["questions"]] == questions
    assert [f["code"] for f in result["flags"]] == flags
    assert [b.split(":")[0] for b in quote["blockers"]] == blockers
    if gross is None:
        assert quote["totals"] is None
    else:
        assert quote["totals"]["net"] == net
        assert [v["amount"] for v in quote["totals"]["vat"]] == [vat]
        assert quote["totals"]["gross"] == gross


@pytest.mark.parametrize("example", load_examples(), ids=lambda e: e["key"])
def test_every_fact_points_at_the_customers_own_words(example, services):
    text = text_of(example)
    result = build(Reading(**example["reading"]), text, services)
    assert "unverified" not in [f["code"] for f in result["flags"]]
    for fact in result["facts"]:
        assert text[slice(*fact["span"])] == fact["sentence"]
