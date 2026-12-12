"""Corporate Gift Order Portal - FastAPI backend.

One order link for company gift buyers: pick a gift box, upload the
recipient spreadsheet, fix the flagged rows, submit. The shop sees every
corporate order on one dashboard with gift tags and a shipping CSV.
All shop, company and recipient data in this repo is fictional.
"""
from __future__ import annotations

import csv
import html
import io
import json
import os
import sqlite3
import time
from datetime import date, datetime, timezone
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

try:
    from . import validation as v
except ImportError:  # run as a script from the backend folder
    import validation as v

DB_PATH = os.environ.get("GIFT_DB", str(Path(__file__).with_name("gifts.db")))
STATIC = Path(__file__).resolve().parent.parent / "web" / "dist"
SHIPPING_EACH = 12.0
STATUSES = ["new", "confirmed", "packed", "shipped"]

CATALOG = [
    {"id": "hill-country", "name": "Hill Country Snack Box", "price": 48.0,
     "desc": "Pecan brittle, salsa, tortilla chips, local honey"},
    {"id": "cozy-coffee", "name": "Cozy Coffee Crate", "price": 62.0,
     "desc": "Whole-bean coffee, mug, shortbread, candle"},
    {"id": "executive", "name": "Executive Gift Tower", "price": 95.0,
     "desc": "Chocolates, cheese straws, sparkling cider, nuts"},
]

app = FastAPI(title="Corporate Gift Order Portal")


def db() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con


def init_db() -> None:
    with db() as con:
        con.executescript(
            """
            CREATE TABLE IF NOT EXISTS orders(
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              number TEXT, company TEXT, contact_name TEXT, contact_email TEXT,
              gift_id TEXT, delivery_date TEXT, status TEXT, source TEXT,
              quote TEXT, created_at TEXT, processing_ms REAL);
            CREATE TABLE IF NOT EXISTS recipients(
              id INTEGER PRIMARY KEY AUTOINCREMENT, order_id INTEGER,
              name TEXT, company TEXT, address1 TEXT, address2 TEXT,
              city TEXT, state TEXT, zip TEXT, message TEXT);
            """
        )


init_db()


class Recipient(BaseModel):
    name: str = ""
    company: str = ""
    address1: str = ""
    address2: str = ""
    city: str = ""
    state: str = ""
    zip: str = ""
    message: str = ""


class OrderIn(BaseModel):
    company: str = Field(min_length=1)
    contact_name: str = Field(min_length=1)
    contact_email: str = Field(min_length=3)
    gift_id: str
    delivery_date: date
    recipients: list[Recipient]
    source: str = "order link"


class StatusIn(BaseModel):
    status: str


def gift(gift_id: str) -> dict:
    for g in CATALOG:
        if g["id"] == gift_id:
            return g
    raise HTTPException(404, "Unknown gift box")


@app.get("/api/catalog")
def catalog():
    return {"gifts": CATALOG, "card_max_chars": v.CARD_MAX_CHARS,
            "earliest_delivery": v.earliest_delivery().isoformat(),
            "shipping_each": SHIPPING_EACH,
            "discounts": [{"min": 10, "rate": 0.10}, {"min": 25, "rate": 0.15}, {"min": 50, "rate": 0.20}]}


@app.post("/api/parse-csv")
async def parse_csv(file: UploadFile = File(...)):
    t0 = time.perf_counter()
    text = (await file.read()).decode("utf-8", errors="replace")
    rows = v.check_list(v.parse_csv(text))
    return {"rows": rows, "problem_rows": sum(1 for r in rows if r["problems"]),
            "processing_ms": round((time.perf_counter() - t0) * 1000, 1)}


@app.post("/api/check")
def check(rows: list[Recipient]):
    checked = v.check_list([r.model_dump() for r in rows])
    return {"rows": checked, "problem_rows": sum(1 for r in checked if r["problems"])}


@app.post("/api/quote")
def make_quote(gift_id: str, count: int):
    return v.quote(gift(gift_id)["price"], count, SHIPPING_EACH)


def _create_order(o: OrderIn) -> dict:
    t0 = time.perf_counter()
    g = gift(o.gift_id)
    if not o.recipients:
        raise HTTPException(422, {"error": "The recipient list is empty"})
    checked = v.check_list([r.model_dump() for r in o.recipients])
    bad = [r for r in checked if r["problems"]]
    if bad:
        raise HTTPException(422, {"error": f"{len(bad)} recipient rows need fixing", "rows": bad})
    if o.delivery_date < v.earliest_delivery():
        raise HTTPException(422, {"error": f"Earliest delivery date is {v.earliest_delivery().isoformat()}"})
    q = v.quote(g["price"], len(checked), SHIPPING_EACH)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with db() as con:
        cur = con.execute(
            "INSERT INTO orders(company,contact_name,contact_email,gift_id,delivery_date,status,source,quote,created_at)"
            " VALUES(?,?,?,?,?,?,?,?,?)",
            (o.company, o.contact_name, o.contact_email.lower(), o.gift_id, o.delivery_date.isoformat(),
             "new", o.source, json.dumps(q), now))
        oid = cur.lastrowid
        number = f"GO-{1000 + oid}"
        con.executemany(
            "INSERT INTO recipients(order_id,name,company,address1,address2,city,state,zip,message)"
            " VALUES(?,?,?,?,?,?,?,?,?)",
            [(oid, r["name"], r["company"], r["address1"], r["address2"], r["city"], r["state"], r["zip"],
              r["message"]) for r in checked])
        ms = round((time.perf_counter() - t0) * 1000, 1)
        con.execute("UPDATE orders SET number=?, processing_ms=? WHERE id=?", (number, ms, oid))
    return {"id": oid, "number": number, "quote": q, "processing_ms": ms}


@app.post("/api/orders")
def create_order(o: OrderIn):
    return _create_order(o)


@app.post("/api/inbound")
def inbound(o: OrderIn):
    """For n8n: an order that arrived by email (CSV attachment) or DM."""
    if o.source == "order link":
        o.source = "email"
    return _create_order(o)


def _order_row(con, r) -> dict:
    n = con.execute("SELECT COUNT(*) FROM recipients WHERE order_id=?", (r["id"],)).fetchone()[0]
    d = dict(r)
    d["quote"] = json.loads(d["quote"])
    d["recipients"] = n
    d["gift"] = gift(d["gift_id"])["name"]
    return d


@app.get("/api/orders")
def list_orders():
    with db() as con:
        rows = con.execute("SELECT * FROM orders ORDER BY id DESC").fetchall()
        orders = [_order_row(con, r) for r in rows]
    open_orders = [o for o in orders if o["status"] != "shipped"]
    return {"orders": orders,
            "stats": {"open_orders": len(open_orders),
                      "gifts_to_pack": sum(o["recipients"] for o in open_orders),
                      "open_value": round(sum(o["quote"]["total"] for o in open_orders), 2)}}


@app.get("/api/orders/{oid}")
def get_order(oid: int):
    with db() as con:
        r = con.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone()
        if not r:
            raise HTTPException(404, "Order not found")
        d = _order_row(con, r)
        d["recipient_list"] = [dict(x) for x in con.execute(
            "SELECT name,company,address1,address2,city,state,zip,message FROM recipients WHERE order_id=? ORDER BY id",
            (oid,))]
    return d


@app.post("/api/orders/{oid}/status")
def set_status(oid: int, s: StatusIn):
    if s.status not in STATUSES:
        raise HTTPException(422, f"status must be one of {STATUSES}")
    with db() as con:
        if con.execute("UPDATE orders SET status=? WHERE id=?", (s.status, oid)).rowcount == 0:
            raise HTTPException(404, "Order not found")
    return {"ok": True}


@app.get("/api/reorder")
def reorder(email: str):
    """Load the company's most recent order so a repeat buyer starts from last year's list."""
    with db() as con:
        r = con.execute("SELECT * FROM orders WHERE contact_email=? ORDER BY id DESC LIMIT 1",
                        (email.strip().lower(),)).fetchone()
        if not r:
            raise HTTPException(404, "No earlier order for this email")
        rec = [dict(x) for x in con.execute(
            "SELECT name,company,address1,address2,city,state,zip,message FROM recipients WHERE order_id=? ORDER BY id",
            (r["id"],))]
    return {"number": r["number"], "company": r["company"], "contact_name": r["contact_name"],
            "gift_id": r["gift_id"], "delivery_date": r["delivery_date"],
            "rows": v.check_list(rec)}


@app.get("/api/orders/{oid}/shipping.csv", response_class=PlainTextResponse)
def shipping_csv(oid: int):
    d = get_order(oid)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Order", "Recipient", "Company", "Address1", "Address2", "City", "State", "ZIP", "Item"])
    for r in d["recipient_list"]:
        w.writerow([d["number"], r["name"], r["company"], r["address1"], r["address2"], r["city"], r["state"],
                    r["zip"], d["gift"]])
    return PlainTextResponse(buf.getvalue(), media_type="text/csv")


@app.get("/api/orders/{oid}/tags", response_class=HTMLResponse)
def gift_tags(oid: int):
    d = get_order(oid)
    e = html.escape
    cards = "".join(
        f'<div class="tag"><div class="to">To: {e(r["name"])}</div><p>{e(r["message"] or "Happy holidays!")}</p>'
        f'<div class="from">From: {e(d["company"])}</div><div class="meta">{e(d["number"])} &middot; {i + 1}/{d["recipients"]}</div></div>'
        for i, r in enumerate(d["recipient_list"]))
    return f"""<!doctype html><html><head><meta charset="utf-8"><title>Gift tags {e(d['number'])}</title>
<style>body{{font-family:Inter,system-ui,sans-serif;margin:24px;background:#f6f3ee}}h1{{font-size:20px;margin:0 0 4px}}
.sub{{color:#6b6257;margin-bottom:16px;font-size:14px}}.grid{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}}
.tag{{background:#fff;border:1px dashed #b9a88f;border-radius:10px;padding:14px;min-height:120px;position:relative}}
.to{{font-weight:700;color:#7a2e2e}}p{{font-size:14px;line-height:1.35;margin:8px 0 22px}}.from{{font-size:13px;color:#444}}
.meta{{position:absolute;right:10px;bottom:8px;font-size:11px;color:#9a8f80}}@media print{{body{{background:#fff}}}}</style></head>
<body><h1>Gift tags &middot; {e(d['number'])} &middot; {e(d['company'])}</h1>
<div class="sub">{d['recipients']} tags &middot; {e(d['gift'])} &middot; deliver by {e(d['delivery_date'])}</div>
<div class="grid">{cards}</div></body></html>"""


if STATIC.exists():
    app.mount("/assets", StaticFiles(directory=STATIC / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        return FileResponse(STATIC / "index.html")
