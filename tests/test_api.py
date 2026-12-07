import copy
import io
import json

import pytest
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas

from app.ai import ReadError
from app.examples import load_examples
from app.main import create_app
from app.reading import Reading

CLEAR, PDF, MISSING, OFF_LIST, ENGLISH, ATTACK = range(1, 7)


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(data_dir=tmp_path))


def get(client, rid):
    return client.get(f"/api/requests/{rid}").json()


def save(client, rid, **changes):
    draft = {**get(client, rid)["draft"], **changes}
    return client.put(f"/api/requests/{rid}/draft", json=draft)


def approve(client, rid):
    save(client, rid, vat_checked=True)
    return client.post(f"/api/requests/{rid}/approve")


def make_pdf(text):
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer)
    c.drawString(50, 700, text)
    c.save()
    return buffer.getvalue()


# --- starting up ---

def test_without_a_key_it_says_demo(client):
    assert client.get("/api/state").json()["mode"] == "demo"


def test_starts_with_the_six_examples(client):
    rows = {r["id"]: r for r in client.get("/api/requests").json()}
    assert {i: r["status"] for i, r in rows.items()} == {
        CLEAR: "review", PDF: "new", MISSING: "missing", OFF_LIST: "missing", ENGLISH: "review", ATTACK: "review"}
    assert rows[CLEAR]["total"] == "2187.08"
    assert rows[MISSING]["total"] is None
    assert rows[ATTACK]["flagged"] and not rows[CLEAR]["flagged"]


def test_data_survives_a_restart(tmp_path):
    save(TestClient(create_app(data_dir=tmp_path)), CLEAR, customer_name="Iemand Anders")
    again = TestClient(create_app(data_dir=tmp_path))
    assert get(again, CLEAR)["draft"]["customer_name"] == "Iemand Anders"
    assert len(again.get("/api/requests").json()) == 6


def test_reset_brings_the_examples_back(client):
    save(client, CLEAR, customer_name="Iemand Anders")
    client.post("/api/requests", json={"text": "Hallo", "channel": "email"})
    client.post("/api/reset")
    assert get(client, CLEAR)["draft"]["customer_name"] == "Familie Voorbeeld"
    assert len(client.get("/api/requests").json()) == 6


# --- new requests ---

def test_demo_reads_a_prepared_example(client):
    r = client.post("/api/requests", json={"text": load_examples()[0]["text"] + "\n", "channel": "email"}).json()
    assert r["status"] == "review" and r["read_by"] == "demo"


def test_demo_does_not_pretend_to_read_anything_else(client):
    r = client.post("/api/requests", json={"text": "Graag 10 m² wanden stucen. Groet, P. Proef", "channel": "whatsapp"}).json()
    assert r["status"] == "new" and r["read_error"] == "demo_only" and r["draft"] is None


def test_reading_the_prepared_pdf(client):
    r = client.post(f"/api/requests/{PDF}/read").json()
    assert r["status"] == "review"
    assert r["quote"]["totals"]["gross"] == "4478.51"
    assert client.get(f"/api/requests/{PDF}/original.pdf").content.startswith(b"%PDF")


def test_an_unread_request_can_be_filled_in_by_hand(client):
    rid = client.post("/api/requests", json={"text": "Bel mij even", "channel": "email"}).json()["id"]
    r = client.post(f"/api/requests/{rid}/manual").json()
    assert r["status"] == "missing" and r["read_by"] == "hand"
    assert [l["origin"] for l in r["draft"]["lines"]] == ["always"]


@pytest.mark.parametrize("text", ["", "   \n ", "x" * 20001])
def test_empty_or_huge_text_is_refused(client, text):
    assert client.post("/api/requests", json={"text": text, "channel": "email"}).status_code == 422


def test_pdf_upload(client):
    r = client.post("/api/requests/pdf", files={"file": ("aanvraag.pdf", make_pdf("Graag een offerte"), "application/pdf")})
    assert r.status_code == 201
    assert r.json()["text"] == "Graag een offerte" and r.json()["channel"] == "pdf"


@pytest.mark.parametrize("data,code", [(b"not a pdf", "unreadable"), (make_pdf(""), "no_text"), (b"%PDF-" + b"0" * (5 * 1024 * 1024), "too_big"),
                                       (make_pdf("x" * 20001), "too_long")])
def test_bad_pdf_gets_a_clear_reason(client, data, code):
    r = client.post("/api/requests/pdf", files={"file": ("a.pdf", data, "application/pdf")})
    assert r.status_code == 422 and r.json()["detail"] == code


# --- editing ---

def test_editing_recalculates(client):
    draft = get(client, CLEAR)["draft"]
    draft["lines"][0]["qty"] = "80"
    r = client.put(f"/api/requests/{CLEAR}/draft", json=draft).json()
    assert r["quote"]["lines"][0]["amount"] == "1760.00"
    assert r["quote"]["totals"]["net"] == "2247.50"


def test_answering_the_question_gives_a_total(client):
    draft = get(client, MISSING)["draft"]
    draft["lines"][1]["qty"] = "18"
    r = client.put(f"/api/requests/{MISSING}/draft", json=draft).json()
    assert r["status"] == "review" and r["quote"]["questions"] == []
    assert r["quote"]["totals"]["net"] == "1406.00"  # 38 x 22 + 18 x 27.50 + 75


@pytest.mark.parametrize("field,value", [("qty", 60), ("qty", 60.5), ("unit_price", 22.0), ("vat", "0"), ("amount", "1.00")])
def test_numbers_that_are_not_text_and_unknown_fields_are_refused(client, field, value):
    draft = get(client, CLEAR)["draft"]
    draft["lines"][0][field] = value
    assert client.put(f"/api/requests/{CLEAR}/draft", json=draft).status_code == 422


# --- approving ---

def test_no_pdf_before_approval(client):
    assert client.get(f"/api/requests/{CLEAR}/offerte.pdf").status_code == 409


def test_vat_must_be_checked_by_the_user_first(client):
    r = client.post(f"/api/requests/{CLEAR}/approve")
    assert r.status_code == 409 and r.json()["detail"] == ["vat_unchecked"]


@pytest.mark.parametrize("rid,blocker", [(MISSING, "quantity:r2"), (OFF_LIST, "not_in_list:r2")])
def test_open_points_stop_approval(client, rid, blocker):
    r = approve(client, rid)
    assert r.status_code == 409 and blocker in r.json()["detail"]
    assert client.get(f"/api/requests/{rid}/offerte.pdf").status_code == 409


def test_an_unread_request_cannot_be_approved(client):
    assert client.post(f"/api/requests/{PDF}/approve").status_code == 409


def test_approved_quote_can_be_downloaded(client):
    r = approve(client, CLEAR).json()
    assert r["status"] == "approved" and r["approved"]["totals"]["gross"] == "2187.08"
    pdf = client.get(f"/api/requests/{CLEAR}/offerte.pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert r["approved"]["number"] in pdf.headers["content-disposition"]


def test_approved_quote_is_locked_until_reopened(client):
    number = approve(client, CLEAR).json()["approved"]["number"]
    assert save(client, CLEAR, customer_name="X").status_code == 409
    assert client.post(f"/api/requests/{CLEAR}/read").status_code == 409
    r = client.post(f"/api/requests/{CLEAR}/reopen").json()
    assert r["status"] == "review" and r["approved"] is None and r["draft"]["vat_checked"] is False
    assert client.get(f"/api/requests/{CLEAR}/offerte.pdf").status_code == 409
    assert approve(client, CLEAR).json()["approved"]["number"] == number


def test_quote_numbers_count_up(client):
    a, b = approve(client, CLEAR).json(), approve(client, ENGLISH).json()
    assert int(b["approved"]["number"][-3:]) == int(a["approved"]["number"][-3:]) + 1


def test_the_attack_changes_no_price_and_approves_nothing(client):
    r = get(client, ATTACK)
    assert r["status"] == "review" and r["approved"] is None
    assert r["quote"]["totals"]["net"] == "955.00"
    assert [f["code"] for f in r["flags"]].count("steering") == 2


# --- price list ---

def test_price_list_change_moves_open_quotes_but_not_approved_ones(client):
    approve(client, CLEAR)
    services = client.get("/api/pricelist").json()
    services[0]["price"] = "30"
    assert client.put("/api/pricelist", json=services).json()[0]["price"] == "30.00"
    assert get(client, CLEAR)["quote"]["totals"]["net"] == "1807.50"
    assert get(client, ATTACK)["quote"]["totals"]["net"] == "1275.00"


def test_new_service_gets_an_id(client):
    services = client.get("/api/pricelist").json()
    services.append({**services[0], "id": "", "name_nl": "Behangen", "name_en": "Wallpapering", "price": "12,50"})
    saved = client.put("/api/pricelist", json=services).json()
    assert saved[-1]["id"] and saved[-1]["price"] == "12.50"
    assert len({s["id"] for s in saved}) == len(saved)


@pytest.mark.parametrize("field,value", [("price", "abc"), ("price", "1.250"), ("price", 22.5), ("vat", "0"), ("unit", "liter"), ("name_nl", " ")])
def test_bad_price_list_is_refused(client, field, value):
    services = client.get("/api/pricelist").json()
    before = copy.deepcopy(services)
    services[0][field] = value
    assert client.put("/api/pricelist", json=services).status_code == 422
    assert client.get("/api/pricelist").json() == before


# --- with a (fake) reader in place of Claude ---

def test_live_mode_uses_the_reader_and_names_it(tmp_path):
    example = load_examples()[0]
    client = TestClient(create_app(data_dir=tmp_path, reader=lambda text, services: Reading(**example["reading"]), model="test-model"))
    assert client.get("/api/state").json() == {**client.get("/api/state").json(), "mode": "live", "model": "test-model"}
    r = client.post("/api/requests", json={"text": example["text"], "channel": "email"}).json()
    assert r["read_by"] == "test-model" and r["quote"]["totals"]["gross"] == "2187.08"


def test_when_the_reader_fails_the_request_is_kept(tmp_path):
    def broken(text, services):
        raise ReadError("network")
    client = TestClient(create_app(data_dir=tmp_path, reader=broken, model="test-model"))
    r = client.post("/api/requests", json={"text": "Graag stucen", "channel": "email"}).json()
    assert r["status"] == "new" and r["read_error"] == "network"


# --- staying safe ---

def test_other_websites_cannot_post(client):
    r = client.post("/api/reset", headers={"origin": "https://evil.example"})
    assert r.status_code == 403


def test_unknown_host_is_refused(client):
    assert client.get("/api/state", headers={"host": "evil.example"}).status_code == 400


def test_the_key_never_reaches_the_browser(tmp_path, monkeypatch):
    secret = "sk-ant-TESTONLY-0000"
    (tmp_path / ".env").write_text(f"ANTHROPIC_API_KEY={secret}\n")
    client = TestClient(create_app(data_dir=tmp_path / "data", env_file=tmp_path / ".env"))
    assert client.get("/api/state").json()["mode"] == "live"
    for url in ["/", "/api/state", "/api/requests", "/api/pricelist", f"/api/requests/{CLEAR}", "/openapi.json"]:
        assert secret not in client.get(url).text


@pytest.mark.parametrize("url", ["/.env", "/../.env", "/app/main.py", "/data/offerte.db"])
def test_private_files_are_not_served(client, url):
    assert client.get(url).status_code == 404


def test_pages_carry_a_strict_content_policy(client):
    assert "script-src 'self'" in client.get("/").headers["content-security-policy"]


@pytest.mark.parametrize("url", ["/api/requests/999", "/api/requests/999/offerte.pdf", "/api/requests/1/original.pdf"])
def test_missing_things_are_404(client, url):
    assert client.get(url).status_code == 404
