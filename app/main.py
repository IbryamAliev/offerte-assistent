"""The web app: a small API plus the files in web/."""
from __future__ import annotations

import secrets
from datetime import date, timedelta
from pathlib import Path
from typing import Callable, List, Literal, Optional
from urllib.parse import urlparse

import anthropic
from dotenv import dotenv_values
from fastapi import FastAPI, HTTPException, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, field_validator
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .ai import ReadError, read_with_claude
from .engine import compute, parse_decimal
from .examples import load_seed, prepared_reading
from .pdf_in import MAX_BYTES, MAX_CHARS, PdfError, pdf_text
from .pdf_out import quote_pdf
from .reading import Reading, build
from .store import Store

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MODEL = "claude-opus-5-5"
VALID_DAYS = 30

Unit = Literal["m2", "m1", "stuk", "uur", "keer"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NewRequest(Strict):
    text: str = Field(max_length=MAX_CHARS)
    channel: Literal["email", "whatsapp"]

    @field_validator("text")
    @classmethod
    def not_empty(cls, v):
        if not v.strip():
            raise ValueError("empty")
        return v.strip()


class Line(Strict):
    id: str = Field(max_length=20)
    origin: Literal["request", "always", "hand"]
    service_id: Optional[str]
    label: str = Field(max_length=120)
    room: str = Field(max_length=60)
    unit: Unit
    qty: str = Field(max_length=20)  # numbers stay text all the way, so nothing becomes a float
    unit_price: str = Field(max_length=20)
    vat: Literal["", "9", "21"]


class Draft(Strict):
    lang: Literal["nl", "en"]
    customer_name: str = Field(max_length=120)
    address: str = Field(max_length=200)
    contact: str = Field(max_length=200)
    timing: str = Field(max_length=200)
    vat_checked: bool
    lines: List[Line] = Field(max_length=100)


class Service(Strict):
    id: str = Field(max_length=40, pattern=r"^[a-z0-9_]*$")
    name_nl: str = Field(min_length=1, max_length=80)
    name_en: str = Field(max_length=80)
    unit: Unit
    price: str
    vat: Literal["9", "21"]
    always: bool
    question_nl: str = Field(max_length=200)
    question_en: str = Field(max_length=200)

    @field_validator("name_nl", mode="before")
    @classmethod
    def trim(cls, v):
        return v.strip() if isinstance(v, str) else v

    @field_validator("price")
    @classmethod
    def exact_price(cls, v):
        price = parse_decimal(v)
        if price is None:
            raise ValueError("price")
        return str(price)


def claude_from_env(env_file: Path):
    """(reader, model) when .env holds a key, otherwise (None, None): demo mode."""
    env = dotenv_values(env_file)
    key = (env.get("ANTHROPIC_API_KEY") or "").strip()
    if not key:
        return None, None
    model = (env.get("CLAUDE_MODEL") or "").strip() or DEFAULT_MODEL
    client = anthropic.Anthropic(api_key=key, timeout=90.0)
    return (lambda text, services: read_with_claude(text, services, client, model)), model


def create_app(data_dir: Path, env_file: Optional[Path] = None,
               reader: Optional[Callable] = None, model: Optional[str] = None) -> FastAPI:
    if env_file:
        reader, model = claude_from_env(env_file)
    app = FastAPI(title="Offerte-assistent")
    store = Store(Path(data_dir) / "offerte.db")
    company = load_seed("company.json")

    @app.middleware("http")
    async def guard(request: Request, call_next):
        origin = request.headers.get("origin")
        if request.method not in ("GET", "HEAD") and origin and urlparse(origin).netloc != request.headers.get("host"):
            return JSONResponse({"detail": "other_site"}, status_code=403)
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
            "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-cache"
        return response

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])

    # --- helpers ---

    def find(rid: int) -> dict:
        record = store.get(rid)
        if record is None:
            raise HTTPException(404)
        return record

    def find_open(rid: int) -> dict:
        record = find(rid)
        if record["approved"]:
            raise HTTPException(409, "approved")
        return record

    def status(record: dict, quote: Optional[dict]) -> str:
        if record["approved"]:
            return "approved"
        if record["content"] is None:
            return "new"
        return "review" if quote["ready"] else "missing"

    def quote_of(record: dict, services: list) -> Optional[dict]:
        if record["approved"]:
            a = record["approved"]
            return {"lines": a["lines"], "totals": a["totals"], "blockers": [], "questions": [], "ready": True}
        return compute(record["content"]["draft"], services) if record["content"] else None

    def view(record: dict) -> dict:
        quote = quote_of(record, store.services())
        content = record["content"] or {"facts": [], "flags": [], "draft": None}
        return {
            **{k: record[k] for k in ("id", "created_at", "channel", "text", "read_by", "read_error", "approved")},
            **content, "has_file": record["file"] is not None, "quote": quote, "status": status(record, quote),
        }

    def read(rid: int) -> dict:
        record, services = find(rid), store.services()
        try:
            if reader:
                reading, read_by = reader(record["text"], services), model
            else:
                prepared = prepared_reading(record["text"])
                if prepared is None:
                    raise ReadError("demo_only")
                reading, read_by = Reading(**prepared), "demo"
            store.update(rid, content=build(reading, record["text"], services), read_by=read_by, read_error=None)
        except ReadError as e:
            store.update(rid, read_error=e.code)
        return view(find(rid))

    # --- API ---

    @app.get("/api/state")
    def get_state():
        return {"mode": "live" if reader else "demo", "model": model, "company": company}

    @app.post("/api/reset")
    def reset():
        store.reset()
        return {"ok": True}

    @app.get("/api/requests")
    def list_requests():
        services, rows = store.services(), []
        for record in store.all():
            quote = quote_of(record, services)
            content = record["content"] or {"flags": [], "draft": {}}
            rows.append({
                "id": record["id"], "created_at": record["created_at"], "channel": record["channel"],
                "status": status(record, quote), "customer": content["draft"].get("customer_name", ""),
                "excerpt": " ".join(record["text"].split())[:160],
                "total": quote["totals"]["gross"] if quote and quote["totals"] else None,
                "flagged": any(f["code"] == "steering" for f in content["flags"]),
            })
        return rows

    @app.post("/api/requests", status_code=201)
    def add_text(body: NewRequest):
        return read(store.add(body.channel, body.text))

    @app.post("/api/requests/pdf", status_code=201)
    def add_pdf(file: UploadFile):
        data = file.file.read(MAX_BYTES + 1)
        try:
            text = pdf_text(data)
        except PdfError as e:
            raise HTTPException(422, e.code)
        return read(store.add("pdf", text, data))

    @app.get("/api/requests/{rid}")
    def get_request(rid: int):
        return view(find(rid))

    @app.post("/api/requests/{rid}/read")
    def read_request(rid: int):
        find_open(rid)
        return read(rid)

    @app.post("/api/requests/{rid}/manual")
    def fill_in_by_hand(rid: int):
        record = find_open(rid)
        empty = Reading(language="nl", customer_name=None, address=None, contact=None, timing=None, work=[], steering=[])
        store.update(rid, content=build(empty, record["text"], store.services()), read_by="hand", read_error=None)
        return view(find(rid))

    @app.put("/api/requests/{rid}/draft")
    def save_draft(rid: int, draft: Draft):
        record = find_open(rid)
        if record["content"] is None:
            raise HTTPException(409, "not_read")
        store.update(rid, content={**record["content"], "draft": draft.model_dump()})
        return view(find(rid))

    @app.post("/api/requests/{rid}/approve")
    def approve(rid: int):
        record = find_open(rid)
        if record["content"] is None:
            raise HTTPException(409, ["not_read"])
        draft = record["content"]["draft"]
        quote = compute(draft, store.services())
        blockers = quote["blockers"] + ([] if draft["vat_checked"] else ["vat_unchecked"])
        if blockers:
            raise HTTPException(409, blockers)
        today = date.today()
        number = record["number"] or store.next_number(today.year)
        store.update(rid, number=number, approved={
            "number": number, "date": today.isoformat(), "valid_until": (today + timedelta(days=VALID_DAYS)).isoformat(),
            "company": company, **{k: draft[k] for k in ("customer_name", "address", "contact", "timing")},
            "lines": quote["lines"], "totals": quote["totals"],
        })
        return view(find(rid))

    @app.post("/api/requests/{rid}/reopen")
    def reopen(rid: int):
        record = find(rid)
        if not record["approved"]:
            raise HTTPException(409, "not_approved")
        content = record["content"]
        content["draft"]["vat_checked"] = False
        store.update(rid, approved=None, content=content)
        return view(find(rid))

    def pdf_response(data: bytes, name: str, attachment: bool) -> Response:
        kind = "attachment" if attachment else "inline"
        return Response(data, media_type="application/pdf", headers={"Content-Disposition": f'{kind}; filename="{name}"'})

    @app.get("/api/requests/{rid}/offerte.pdf")
    def download_quote(rid: int):
        record = find(rid)
        if not record["approved"]:
            raise HTTPException(409, "not_approved")
        return pdf_response(quote_pdf(record["approved"]), f"offerte-{record['approved']['number']}.pdf", True)

    @app.get("/api/requests/{rid}/original.pdf")
    def original(rid: int):
        record = find(rid)
        if record["file"] is None:
            raise HTTPException(404)
        return pdf_response(record["file"], f"aanvraag-{rid}.pdf", False)

    @app.get("/api/pricelist")
    def get_pricelist():
        return store.services()

    @app.put("/api/pricelist")
    def save_pricelist(services: List[Service]):
        saved = [s.model_dump() for s in services]
        for s in saved:
            s["id"] = s["id"] or f"s_{secrets.token_hex(3)}"
            s["name_en"] = s["name_en"].strip() or s["name_nl"]
        if len({s["id"] for s in saved}) != len(saved):
            raise HTTPException(422, "duplicate_id")
        store.save_services(saved)
        return saved

    app.mount("/", StaticFiles(directory=ROOT / "web", html=True))
    return app
