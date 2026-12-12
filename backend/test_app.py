"""Tests for the Corporate Gift Order Portal. Run: python -m pytest -q"""
import os
import tempfile
from datetime import date, timedelta
from pathlib import Path

os.environ["GIFT_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")

from fastapi.testclient import TestClient  # noqa: E402

from backend import app as a  # noqa: E402
from backend import validation as v  # noqa: E402
from backend.seed import seed  # noqa: E402

client = TestClient(a.app)
SAMPLE = Path(__file__).resolve().parent.parent / "sample-data" / "ridgeway-recipients-2026.csv"


def good_row(**kw):
    r = {"name": "Jane Doe", "company": "Doe Co", "address1": "1 Main St", "address2": "",
         "city": "Austin", "state": "TX", "zip": "78701", "message": "Happy holidays!"}
    r.update(kw)
    return r


def delivery():
    return (v.earliest_delivery() + timedelta(days=2)).isoformat()


def setup_function():
    seed()


def test_parse_messy_headers():
    rows = v.parse_csv("Recipient Name,Street Address,City,ST,Postal Code,Card Message\n"
                       "Ann,5 Pine Rd,Dallas,TX,75201,Hi\n")
    assert rows[0]["name"] == "Ann" and rows[0]["zip"] == "75201" and rows[0]["message"] == "Hi"


def test_sample_csv_flags_exactly_three_rows():
    r = client.post("/api/parse-csv", files={"file": ("list.csv", SAMPLE.read_bytes(), "text/csv")})
    body = r.json()
    assert r.status_code == 200 and len(body["rows"]) == 12
    flagged = {row["row"]: row["problems"][0]["msg"] for row in body["rows"] if row["problems"]}
    assert set(flagged) == {4, 7, 10}
    assert "leading zero" in flagged[4] and "02116" in flagged[4]
    assert "in TX, not TN" in flagged[7]
    assert "Duplicate of row 2" in flagged[10]


def test_zip_state_and_formats():
    assert v.zip_state("02116") == "MA" and v.zip_state("37219") == "TN" and v.zip_state("78701") == "TX"
    assert v.check_row(good_row(zip="7870")) [0]["fix"] == "07870"
    assert "not a valid ZIP" in v.check_row(good_row(zip="ABCDE"))[0]["msg"]
    assert "not a US state" in v.check_row(good_row(state="XX"))[0]["msg"]
    assert v.check_row(good_row(zip="78701-1234")) == []


def test_missing_fields_and_long_message():
    p = v.check_row(good_row(address1="", message="x" * 151))
    msgs = " ".join(x["msg"] for x in p)
    assert "Street address is missing" in msgs and "151 characters" in msgs


def test_quote_volume_discounts():
    assert v.quote(48, 9, 12)["discount_rate"] == 0
    q = v.quote(48, 12, 12)
    assert q["discount_rate"] == 0.10 and q["subtotal"] == 576 and q["discount"] == 57.6
    assert q["shipping"] == 144 and q["total"] == 662.4
    assert v.quote(48, 25, 12)["discount_rate"] == 0.15 and v.quote(48, 50, 12)["discount_rate"] == 0.20


def test_order_rejected_until_rows_fixed_then_accepted():
    order = {"company": "Acme", "contact_name": "Al", "contact_email": "al@acme.example",
             "gift_id": "cozy-coffee", "delivery_date": delivery(),
             "recipients": [good_row(), good_row(name="Bo", zip="2116", state="MA", city="Boston")]}
    r = client.post("/api/orders", json=order)
    assert r.status_code == 422 and "1 recipient rows need fixing" in r.json()["detail"]["error"]
    order["recipients"][1]["zip"] = "02116"
    r = client.post("/api/orders", json=order)
    assert r.status_code == 200 and r.json()["number"].startswith("GO-")
    dash = client.get("/api/orders").json()
    assert dash["orders"][0]["company"] == "Acme" and dash["orders"][0]["recipients"] == 2


def test_delivery_date_lead_time():
    order = {"company": "Acme", "contact_name": "Al", "contact_email": "al@acme.example",
             "gift_id": "hill-country", "delivery_date": date.today().isoformat(), "recipients": [good_row()]}
    r = client.post("/api/orders", json=order)
    assert r.status_code == 422 and "Earliest delivery" in r.json()["detail"]["error"]


def test_reorder_loads_last_years_list():
    r = client.get("/api/reorder", params={"email": "DANA@ridgewaytitle.example"})
    assert r.status_code == 200 and r.json()["company"] == "Ridgeway Title & Escrow"
    assert len(r.json()["rows"]) == 2
    assert client.get("/api/reorder", params={"email": "nobody@x.example"}).status_code == 404


def test_tags_csv_status_and_inbound():
    order = {"company": "Email Buyer LLC", "contact_name": "Em", "contact_email": "em@x.example",
             "gift_id": "executive", "delivery_date": delivery(), "source": "email",
             "recipients": [good_row(name="Zed <b>", message="Cheers & thanks")]}
    oid = client.post("/api/inbound", json=order).json()["id"]
    tags = client.get(f"/api/orders/{oid}/tags").text
    assert "Zed &lt;b&gt;" in tags and "Cheers &amp; thanks" in tags
    csv_text = client.get(f"/api/orders/{oid}/shipping.csv").text
    assert "Executive Gift Tower" in csv_text.splitlines()[1]
    assert client.post(f"/api/orders/{oid}/status", json={"status": "packed"}).status_code == 200
    assert client.post(f"/api/orders/{oid}/status", json={"status": "lost"}).status_code == 422
    assert client.get(f"/api/orders/{oid}").json()["source"] == "email"
