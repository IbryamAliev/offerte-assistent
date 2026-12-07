"""The static demo for GitHub Pages."""
import subprocess

import pytest

from scripts.build_static import DOCS, build
from tests.test_web import NODE


def files(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file() and p.name != ".DS_Store"}


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    return build(tmp_path_factory.mktemp("docs") / "out")


def test_docs_folder_is_up_to_date(built):
    assert files(DOCS) == files(built), "run: python -m scripts.build_static"


def test_it_is_marked_as_a_demo(built):
    assert 'data-mode="static"' in (built / "index.html").read_text()
    assert "Public demo" in (built / "js" / "i18n.js").read_text()


def test_it_needs_no_server_and_holds_no_key(built):
    for name, data in files(built).items():
        assert b"sk-ant" not in data and b"ANTHROPIC" not in data, name
    assert "js/api-server.js" not in files(built)


def test_links_are_relative_so_it_works_in_a_subfolder(built):
    html = (built / "index.html").read_text()
    assert 'href="/' not in html and 'src="/' not in html


@pytest.mark.skipif(NODE is None, reason="Node.js is not installed")
def test_the_six_examples_work(built):
    result = subprocess.run([NODE, "tests/static_check.mjs", str(built)], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
