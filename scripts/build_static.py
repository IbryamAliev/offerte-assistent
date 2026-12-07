"""Builds the static demo for GitHub Pages into docs/.   python -m scripts.build_static"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from app.examples import SEED, load_examples, load_seed, text_of
from app.reading import Reading
from app.reading import build as build_draft

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"


def build(out: Path = DOCS) -> Path:
    shutil.rmtree(out, ignore_errors=True)
    hidden = shutil.ignore_patterns(".DS_Store", "api-server.js")
    shutil.copytree(ROOT / "web", out, ignore=hidden)
    shutil.copytree(ROOT / "static", out, dirs_exist_ok=True, ignore=hidden)
    shutil.copytree(ROOT / "app" / "fonts", out / "pdf-fonts", ignore=hidden)

    services, requests = load_seed("pricelist.json"), []
    for i, e in enumerate(load_examples(), 1):
        text = text_of(e)
        requests.append({"id": i, "channel": e["channel"], "hours_ago": e["hours_ago"], "read": e["read"], "text": text,
                         "file": e.get("file"), "prepared": build_draft(Reading(**e["reading"]), text, services)})
        if "file" in e:
            (out / "files").mkdir(exist_ok=True)
            shutil.copy(SEED / e["file"], out / "files")
    data = {"company": load_seed("company.json"), "services": services, "requests": requests}
    (out / "js" / "data.js").write_text("export default " + json.dumps(data, ensure_ascii=False, indent=1) + ";\n", encoding="utf-8")

    page = out / "index.html"
    page.write_text(page.read_text(encoding="utf-8").replace('data-mode="server"', 'data-mode="static"')
                    .replace("<title>Offerte-assistent</title>", "<title>Offerte-assistent (demo)</title>"), encoding="utf-8")
    (out / ".nojekyll").write_text("GitHub Pages: serve these files as they are.\n", encoding="utf-8")
    return out


if __name__ == "__main__":
    print(build())
