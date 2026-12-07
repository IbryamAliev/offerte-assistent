"""Checks on the browser code: same prices as the server, and no missing texts."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
JS = ROOT / "web" / "js"
NODE = shutil.which("node") or next(iter(map(str, Path.home().glob(".local/node-*/bin/node"))), None)


@pytest.mark.skipif(NODE is None, reason="Node.js is not installed")
def test_browser_engine_gives_the_same_answers():
    result = subprocess.run([NODE, str(ROOT / "tests" / "engine_check.mjs")], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr


def texts(lang):
    source = (JS / "i18n.js").read_text(encoding="utf-8")
    block = source[source.index(f"  {lang}: {{"):]
    return dict(re.findall(r'^    (\w+): "(.*)",$', block[:block.index("\n  },")], re.M))


def test_both_languages_have_the_same_texts():
    en, nl = texts("en"), texts("nl")
    assert len(en) > 100 and set(en) == set(nl)
    for key in en:
        assert set(re.findall(r"\{\w+\}", en[key])) == set(re.findall(r"\{\w+\}", nl[key])), key


def test_every_text_the_code_asks_for_exists():
    used = set()
    for file in JS.glob("*.js"):
        used |= set(re.findall(r'\bt\("(\w+)"', file.read_text(encoding="utf-8")))
    assert used and used <= set(texts("en"))


def test_customer_text_never_becomes_html():
    for file in JS.glob("*.js"):
        assert not re.search(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write", file.read_text(encoding="utf-8")), file.name
