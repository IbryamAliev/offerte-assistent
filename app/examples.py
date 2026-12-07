"""The prepared examples: invented requests, each with the reading a model would give."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from .pdf_in import pdf_text

SEED = Path(__file__).parent / "seed"


def load_seed(name: str):
    return json.loads((SEED / name).read_text(encoding="utf-8"))


def load_examples() -> list:
    return load_seed("examples.json")


def text_of(example: dict) -> str:
    if "file" in example:
        return pdf_text((SEED / example["file"]).read_bytes())
    return example["text"]


def prepared_reading(text: str) -> Optional[dict]:
    """The prepared reading for this exact request, or None."""
    wanted = " ".join(text.split())
    for example in load_examples():
        if " ".join(text_of(example).split()) == wanted:
            return example["reading"]
    return None
