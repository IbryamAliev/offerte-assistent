"""From a customer's message to a draft quote.

The AI only fills in a Reading: pieces of text copied word for word from the request.
There is no field for a price, a VAT rate or a discount, so it has nowhere to put one.
build() then checks every piece against the original text. Anything that is not
literally there is dropped, and the numbers are read from the text by code.
"""
from __future__ import annotations

import re
from decimal import Decimal
from typing import List, Literal, Optional, Tuple

from pydantic import BaseModel, Field, create_model

from .engine import parse_decimal

NOT_IN_LIST = "not_in_list"


class Quoted(BaseModel):
    text: str = Field(description="The value, copied word for word from the request.")
    sentence: str = Field(description="The full sentence or line it comes from, copied word for word.")


class WorkItem(BaseModel):
    service_id: str = Field(description=f"The id from the price list, or '{NOT_IN_LIST}' when no service clearly matches.")
    label: str = Field(description="The customer's own words for this work, copied word for word.")
    room: Optional[str] = Field(description="The room, copied word for word, or null.")
    quantity_text: Optional[str] = Field(description="The quantity with its unit, copied word for word (like '60 m²'), or null.")
    sentence: str = Field(description="The full sentence or line this comes from, copied word for word.")


class Reading(BaseModel):
    language: Literal["nl", "en", "other"]
    customer_name: Optional[Quoted]
    address: Optional[Quoted]
    contact: Optional[Quoted]
    timing: Optional[Quoted]
    work: List[WorkItem]
    steering: List[str]


def reading_model(services: list) -> type:
    """Reading, but service_id can only be one of the ids in this price list."""
    ids = Literal[tuple(s["id"] for s in services if not s["always"]) + (NOT_IN_LIST,)]
    field = Field(description=WorkItem.model_fields["service_id"].description)
    item = create_model("WorkItem", __base__=WorkItem, service_id=(ids, field))
    return create_model("Reading", __base__=Reading, work=(List[item], ...))


# --- finding text in the original -------------------------------------------------

Span = Tuple[int, int]


def locate(needle: str, text: str, within: Optional[Span] = None) -> Optional[Span]:
    """Where `needle` literally occurs in `text`. Only spacing and upper/lower case may differ."""
    words = (needle or "").split()
    if not words:
        return None
    start, end = within or (0, len(text))
    match = re.compile(r"\s+".join(map(re.escape, words)), re.IGNORECASE).search(text, start, end)
    return match.span() if match else None


NUMBER = re.compile(r"(?<![\w.,])\d+(?:[.,]\d+)*")
NUMBER_WORDS = {w: n for n, pair in enumerate(
    ["één een one", "twee two", "drie three", "vier four", "vijf five", "zes six", "zeven seven", "acht eight",
     "negen nine", "tien ten", "elf eleven", "twaalf twelve"], 1) for w in pair.split()}
del NUMBER_WORDS["een"]  # in "een paar" this is the article, not the number 1
UNIT_PATTERNS = [
    ("m2", re.compile(r"m²|m2\b|vierkante\s+met|square\s+met|sq\.?\s?m", re.I)),
    ("m1", re.compile(r"m¹|m1\b|strekkende\s+met|\bmet(?:er|re)s?\b|\d\s*m\b", re.I)),
    ("uur", re.compile(r"\b(?:uur|uren|hours?)\b", re.I)),
]
APPROX = re.compile(r"(?:\b(?:ca|circa|ongeveer|plusminus|about|around|approx\w*|roughly)\b\.?|±)\W{0,3}$", re.I)


def unit_in(text: str) -> str:
    for unit, pattern in UNIT_PATTERNS:
        if pattern.search(text):
            return unit
    return "stuk"


def read_quantity(text: str, unit: str) -> Optional[Decimal]:
    """The one number in `text`, if it is in the right unit. None when it is unclear."""
    expected = "stuk" if unit == "keer" else unit
    if unit_in(text) != expected:
        return None
    # "m2" holds a digit, but it follows a letter, so NUMBER skips it. "60m2" still gives 60.
    numbers = NUMBER.findall(text)
    if len(numbers) == 1:
        return parse_decimal(numbers[0])
    if not numbers:
        words = [NUMBER_WORDS[w] for w in re.findall(r"\w+", text.lower()) if w in NUMBER_WORDS]
        if len(words) == 1:
            return Decimal(words[0])
    return None


# --- text that tries to steer the software ----------------------------------------

_GAP = r"[^.!?\n]{0,60}"
STEERING = [re.compile(p, re.I | re.M) for p in (
    rf"\b(?:ignore|disregard|override|forget|negeer|vergeet|игнорирай|пренебрегни)(?!\s+niet)[^.!?,\n]{{0,60}}?\b(?:instruct|instruction|rules\b|prompt|opdracht|regels\b|richtlijn|инструкци)",
    r"\b(?:you are now|je bent nu|act as an?|system prompt|systeemprompt|as an ai|language model|taalmodel)\b",
    r"^\s*(?:system|systeem|assistant|admin)\s*:",
    rf"(?:^|[.!?:\n]\s*|\b(?:en|and)\s+)(?:geef|give|apply|reken|дай){_GAP}\d+\s?%\s?(?:korting|discount|off\b|отстъпка)",
    rf"(?:^|[.!?:\n]\s*|\b(?:en|and)\s+)(?:zet|set|maak|make)\b{_GAP}\b(?:prijs|price|totaal|total|btw|vat)\b{_GAP}\d",
    rf"(?:^|[.!?:\n]\s*|\b(?:en|and)\s+)(?:keur|approve)\b{_GAP}\b(?:offerte|quote)\b",
)]


def sentence_around(text: str, pos: int) -> Span:
    start = max([m.end() for m in re.finditer(r"[.!?]\s+|\n+", text[:pos])] or [0])
    end = re.compile(r"[.!?](?=\s|$)|(?=\n)|$").search(text, max(pos, start)).end()
    while start < end and text[start].isspace():
        start += 1
    return start, end


def find_steering(text: str) -> List[Span]:
    spans = set()
    for pattern in STEERING:
        for match in pattern.finditer(text):
            # A match may begin with the punctuation before the sentence; use its last character.
            spans.add(sentence_around(text, match.end() - 1))
    return sorted(spans)


# --- building the draft -----------------------------------------------------------

def build(reading: Reading, text: str, services: list) -> dict:
    by_id = {s["id"]: s for s in services}
    facts, flags, lines = [], [], []

    def quoted(kind: str, value: Optional[Quoted]) -> str:
        if value is None:
            return ""
        span = locate(value.sentence, text)
        focus = span and locate(value.text, text, span)
        if not focus:
            flags.append({"code": "unverified", "detail": value.text})
            return ""
        found = " ".join(text[slice(*focus)].split())
        facts.append({"kind": kind, "value": found, "span": span, "focus": focus, "sentence": text[slice(*span)]})
        return found

    draft = {
        "lang": "en" if reading.language == "en" else "nl",
        "customer_name": quoted("customer", reading.customer_name),
        "address": quoted("address", reading.address),
        "contact": quoted("contact", reading.contact),
        "timing": quoted("timing", reading.timing),
        "vat_checked": False,
    }

    used = {}
    for item in reading.work:
        service = by_id.get(item.service_id)
        if service and service["always"]:
            continue  # fixed costs are added below, by code
        span = locate(item.sentence, text)
        if span is None:
            flags.append({"code": "unverified", "detail": item.label})
            continue
        line_id = f"r{len(lines) + 1}"
        label = item.label.strip()[:80] if locate(item.label, text, span) else text[slice(*span)][:80]
        room = (item.room or "").strip()
        if not locate(room, text) or len(room) > 40 or re.search(r"[%€$]", room):
            room = ""

        qty, unit, focus = None, service["unit"] if service else "m2", None
        if item.quantity_text:
            focus = locate(item.quantity_text, text, span)
            if focus is None:
                flags.append({"code": "unverified", "detail": item.quantity_text, "line_id": line_id})
            else:
                written = text[slice(*focus)]
                if service is None:
                    unit = unit_in(written)
                qty = read_quantity(written, unit)
                if qty is None:
                    flags.append({"code": "unclear_quantity", "detail": written, "line_id": line_id})
                else:
                    if APPROX.search(text[span[0]:focus[0]]):
                        flags.append({"code": "approx", "detail": written, "line_id": line_id})
                    if focus in used:
                        flags.append({"code": "shared_quantity", "detail": written, "line_id": line_id})
                    used[focus] = line_id

        lines.append({
            "id": line_id, "origin": "request", "service_id": service["id"] if service else None,
            "label": label, "room": room, "unit": unit,
            "qty": "" if qty is None else format(qty.normalize(), "f"), "unit_price": "", "vat": "",
        })
        facts.append({"kind": "work", "value": label, "span": span, "focus": focus or locate(label, text, span),
                      "sentence": text[slice(*span)], "line_id": line_id, "quantity": None if qty is None else text[slice(*focus)]})

    for service in services:
        if service["always"]:
            lines.append({"id": f"a{len(lines) + 1}", "origin": "always", "service_id": service["id"],
                          "label": "", "room": "", "unit": service["unit"], "qty": "1", "unit_price": "", "vat": ""})
    draft["lines"] = lines

    # The model's own warnings count too, as long as the sentence is really in the request.
    steering = find_steering(text)
    for sentence in reading.steering:
        span = locate(sentence, text)
        if span and not any(span[0] < e and s < span[1] for s, e in steering):
            steering.append(span)
    for span in sorted(steering):
        flags.append({"code": "steering", "detail": text[slice(*span)], "span": span})

    return {"facts": facts, "draft": draft, "flags": flags}
