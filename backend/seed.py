"""Load fictional demo data: earlier orders on the shop dashboard.

Run from the repo root:  python -m backend.seed
Every company, person and address here is fictional.
"""
import json
import os
from datetime import date, timedelta

from backend import app as a
from backend import validation as v


def row(name, company, address1, city, state, zip_, message=""):
    return {"name": name, "company": company, "address1": address1, "address2": "",
            "city": city, "state": state, "zip": zip_, "message": message}


def insert(con, company, contact, email, gift_id, delivery, status, created, recipients, source="order link"):
    q = v.quote(a.gift(gift_id)["price"], len(recipients), a.SHIPPING_EACH)
    cur = con.execute(
        "INSERT INTO orders(company,contact_name,contact_email,gift_id,delivery_date,status,source,quote,created_at,processing_ms)"
        " VALUES(?,?,?,?,?,?,?,?,?,?)",
        (company, contact, email, gift_id, delivery, status, source, json.dumps(q), created, None))
    oid = cur.lastrowid
    con.execute("UPDATE orders SET number=? WHERE id=?", (f"GO-{1000 + oid}", oid))
    con.executemany(
        "INSERT INTO recipients(order_id,name,company,address1,address2,city,state,zip,message) VALUES(?,?,?,?,?,?,?,?,?)",
        [(oid, r["name"], r["company"], r["address1"], r["address2"], r["city"], r["state"], r["zip"], r["message"])
         for r in recipients])


def seed():
    if os.path.exists(a.DB_PATH):
        os.remove(a.DB_PATH)
    a.init_db()
    today = date.today()
    d = lambda n: (today + timedelta(days=n)).isoformat()
    with a.db() as con:
        # Last year's order from a repeat buyer (used by "Reorder last year's list")
        insert(con, "Ridgeway Title & Escrow", "Dana Whitfield", "dana@ridgewaytitle.example", "hill-country",
               "2025-12-15", "shipped", "2025-12-02T15:10:00+00:00",
               [row("Marcus Lee", "Lee Realty", "410 Oak Hollow Dr", "Austin", "TX", "78745", "Thanks for a great year!"),
                row("Priya Raman", "Raman Law", "88 Congress Ave", "Austin", "TX", "78701", "Happy holidays from Ridgeway!")])
        many = [row(f"Client {i}", "", f"{100 + i} Elm St", "Dallas", "TX", "75201") for i in range(1, 27)]
        insert(con, "Pecan Street Dental", "Lauren Ortiz", "lauren@pecandental.example", "cozy-coffee",
               d(9), "packed", d(-6) + "T14:02:00+00:00", many)
        insert(con, "Brazos Valley Insurance", "Tom Becker", "tom@brazosins.example", "executive",
               d(8), "confirmed", d(-3) + "T16:40:00+00:00", many[:14], source="email")
    print("Seeded fictional demo data into", a.DB_PATH)


if __name__ == "__main__":
    seed()
