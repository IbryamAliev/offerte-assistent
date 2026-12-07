"""The price engine: plain arithmetic, no AI.

Input: a draft quote (lines with a service and a quantity) and the company's price list.
Output: amounts, totals, open questions and the reasons a quote cannot be approved yet.

All money is Decimal. Numbers enter and leave as strings, never as floats.
web/js/engine.js is the same logic for the static demo; tests/vectors.json checks both.
"""
from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

VAT_RATES = ("9", "21")
UNITS = ("m2", "m1", "stuk", "uur", "keer")
UNIT_LABELS = {"m2": "m²", "m1": "m¹", "stuk": "stuks", "uur": "uur", "keer": "keer"}
CENT = Decimal("0.01")

QUESTIONS = {
    "customer_name": {"nl": "Op welke naam mogen wij de offerte zetten?", "en": "What name should we put on the quote?"},
    "timing": {"nl": "Wanneer wilt u het werk laten uitvoeren?", "en": "When would you like the work to be done?"},
    "no_work": {"nl": "Welk werk wilt u laten uitvoeren?", "en": "What work would you like done?"},
    "quantity": {"nl": "Hoeveel {unit} is het voor: {name}?", "en": "How many {unit} for: {name}?"},
}


def money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def parse_decimal(text: Optional[str]) -> Optional[Decimal]:
    """Read a number typed the Dutch or English way. Returns None when it is unclear.

    "1.250" could be 1250 or 1.25, so it is refused rather than guessed.
    """
    if text is None:
        return None
    if not isinstance(text, str):
        raise TypeError("amounts are strings, never floats")
    s = re.sub(r"[\s€]", "", text)
    if not re.fullmatch(r"[0-9]+(?:[.,][0-9]+)*", s):
        return None
    seps = [c for c in s if c in ".,"]
    if not seps:
        whole, frac = s, ""
    elif len(set(seps)) == 2:
        whole, frac = re.split(re.escape(seps[-1]), s)[0], s.rsplit(seps[-1], 1)[1]
        if seps.count(seps[-1]) != 1 or not re.fullmatch(r"[0-9]{1,3}(?:[.,][0-9]{3})+", whole):
            return None
    elif len(seps) > 1:
        if not re.fullmatch(r"[0-9]{1,3}(?:[.,][0-9]{3})+", s):
            return None
        whole, frac = s, ""
    else:
        whole, frac = s.split(seps[0])
    whole = re.sub(r"[.,]", "", whole)
    if len(frac) > 2 or len(whole) > 9:
        return None
    return Decimal(f"{whole}.{frac or '0'}").quantize(CENT)


def _question(key: str, lang: str, blocking: bool, text: Optional[str] = None) -> dict:
    return {"key": key, "text": text or QUESTIONS[key][lang], "blocking": blocking}


def _quantity_question(line: dict, service: Optional[dict], lang: str) -> str:
    text = (service or {}).get("question_" + lang) or ""
    if not text:
        name = (service or {}).get("name_" + lang) or line.get("label") or "?"
        unit = UNIT_LABELS.get((service or line).get("unit"), "")
        text = QUESTIONS["quantity"][lang].format(unit=unit, name=name)
    room = (line.get("room") or "").strip()
    if room:
        text = f"{text.rstrip('?')} ({room})?"
    return text


def compute(draft: dict, services: list) -> dict:
    by_id = {s["id"]: s for s in services}
    lang = "en" if draft.get("lang") == "en" else "nl"
    lines, blockers, questions = [], [], []
    has_work = False

    for raw in draft["lines"]:
        service = by_id.get(raw.get("service_id") or "")
        typed_price = (raw.get("unit_price") or "").strip()
        price = parse_decimal(typed_price) if typed_price else (Decimal(service["price"]) if service else None)
        qty = parse_decimal(raw.get("qty"))
        if qty is not None and qty <= 0:
            qty = None
        vat = raw.get("vat") or (service["vat"] if service else None)
        if not (service and service["always"]):
            has_work = True

        issues = []
        if service is None and not typed_price:
            issues.append("not_in_list")
        elif price is None:
            issues.append("price")
        if qty is None:
            issues.append("quantity")
            if service:
                questions.append(_question("quantity", lang, True, _quantity_question(raw, service, lang)))
        if vat not in VAT_RATES:
            issues.append("vat")
        blockers += [f"{issue}:{raw['id']}" for issue in issues]

        amount = money(qty * price) if qty is not None and price is not None else None
        lines.append({
            "id": raw["id"],
            "name_nl": service["name_nl"] if service else (raw.get("label") or ""),
            "name_en": service["name_en"] if service else (raw.get("label") or ""),
            "room": raw.get("room") or "",
            "unit": service["unit"] if service else (raw.get("unit") or "m2"),
            "qty": None if qty is None else str(qty),
            "unit_price": None if price is None else str(price),
            "price_source": "typed" if typed_price else ("list" if service else None),
            "vat": vat if vat in VAT_RATES else None,
            "amount": None if amount is None else str(amount),
            "issues": issues,
        })

    if not has_work:
        blockers.append("no_work")
        questions.append(_question("no_work", lang, True))

    totals = None
    if not blockers:
        groups = {}
        for line in lines:
            groups[line["vat"]] = groups.get(line["vat"], Decimal(0)) + Decimal(line["amount"])
        vat_rows = [
            {"rate": r, "base": str(groups[r]), "amount": str(money(groups[r] * Decimal(r) / 100))}
            for r in VAT_RATES if r in groups
        ]
        net = sum(groups.values(), Decimal(0))
        gross = net + sum((Decimal(v["amount"]) for v in vat_rows), Decimal(0))
        totals = {"net": str(net), "vat": vat_rows, "gross": str(gross)}

    # These do not change the price, so they come after the totals.
    if not (draft.get("customer_name") or "").strip():
        blockers.append("customer_name")
        questions.append(_question("customer_name", lang, True))
    if not (draft.get("timing") or "").strip():
        questions.append(_question("timing", lang, False))

    return {"lines": lines, "totals": totals, "blockers": blockers, "questions": questions, "ready": not blockers}
