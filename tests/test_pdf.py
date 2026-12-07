import io

import pytest
from pypdf import PdfReader

from app.engine import compute
from app.examples import load_seed
from app.pdf_out import euro, quantity, quote_pdf


def approved(draft_lines, services, **kw):
    quote = compute({"customer_name": "x", "timing": "x", "lang": "nl", "lines": draft_lines}, services)
    return {"number": "2026-001", "date": "2026-12-07", "valid_until": "2027-01-06", "company": load_seed("company.json"),
            "customer_name": "Familie Voorbeeld", "address": "", "contact": "", "timing": "liefst in maart",
            "lines": quote["lines"], "totals": quote["totals"], **kw}


def example_lines():
    return [{"id": "a", "service_id": "stuc_wand", "qty": "60"}, {"id": "b", "service_id": "stuc_plafond", "qty": "15"},
            {"id": "c", "service_id": "bezoek", "qty": "1"}]


def text_of(pdf):
    return " ".join(" ".join(p.extract_text() for p in PdfReader(io.BytesIO(pdf)).pages).split())


@pytest.mark.parametrize("value,expected", [("2187.08", "€ 2.187,08"), ("75.00", "€ 75,00"), ("1234567.80", "€ 1.234.567,80"), ("0.05", "€ 0,05")])
def test_euro_is_written_the_dutch_way(value, expected):
    assert euro(value) == expected


@pytest.mark.parametrize("value,expected", [("60.00", "60"), ("48.50", "48,5"), ("1250.25", "1.250,25")])
def test_quantity(value, expected):
    assert quantity(value) == expected


def test_the_quote_shows_the_worked_example_in_dutch(services):
    text = text_of(quote_pdf(approved(example_lines(), services)))
    for part in ["Offerte", "2026-001", "7 december 2026", "6 januari 2027", "Familie Voorbeeld", "Wanden stucen", "60 m²", "€ 22,00",
                 "€ 1.320,00", "€ 412,50", "€ 75,00", "€ 1.807,50", "21%", "€ 379,58", "€ 2.187,08", "liefst in maart"]:
        assert part in text, part


def test_two_vat_rates_are_listed_separately(services):
    lines = example_lines()
    lines[0]["vat"] = "9"
    text = text_of(quote_pdf(approved(lines, services)))
    assert "Btw 9% over € 1.320,00" in text and "Btw 21% over € 487,50" in text


def test_customer_text_is_printed_as_text_not_markup(services):
    text = text_of(quote_pdf(approved(example_lines(), services, customer_name="<b>A & B</b> <img src='x'/>")))
    assert "<b>A & B</b> <img src='x'/>" in text


def test_names_outside_dutch_are_printed(services):
    assert "Şahin Łukasz Ибрям" in text_of(quote_pdf(approved(example_lines(), services, customer_name="Şahin Łukasz Ибрям")))


def test_it_says_the_company_is_made_up(services):
    assert "verzonnen" in text_of(quote_pdf(approved(example_lines(), services)))


@pytest.mark.parametrize("count,pages", [(8, 1), (45, 2)])
def test_long_quotes_run_on(services, count, pages):
    lines = [{"id": str(i), "service_id": "stuc_wand", "qty": "10", "room": f"Kamer {i}"} for i in range(count)]
    reader = PdfReader(io.BytesIO(quote_pdf(approved(lines, services))))
    assert len(reader.pages) >= pages if pages > 1 else len(reader.pages) == 1
