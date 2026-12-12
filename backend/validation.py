"""Recipient-list checks for corporate gift orders.

Every row of a company's recipient spreadsheet is checked before the order
reaches the shop, so the shop does not find a bad ZIP code or a gift-tag
message that is too long while packing.
"""
from __future__ import annotations

import csv
import io
import re
from datetime import date, timedelta

# First three digits of a US ZIP code -> state (USPS prefix ranges).
# This is a quick sanity check, not full address verification.
_RANGES = [
    (5, 5, "NY"), (10, 27, "MA"), (28, 29, "RI"), (30, 38, "NH"), (39, 49, "ME"),
    (50, 54, "VT"), (55, 55, "MA"), (56, 59, "VT"), (60, 69, "CT"), (70, 89, "NJ"),
    (100, 149, "NY"), (150, 196, "PA"), (197, 199, "DE"), (200, 205, "DC"),
    (206, 219, "MD"), (220, 246, "VA"), (247, 268, "WV"), (270, 289, "NC"),
    (290, 299, "SC"), (300, 319, "GA"), (320, 349, "FL"), (350, 369, "AL"),
    (370, 385, "TN"), (386, 397, "MS"), (398, 399, "GA"), (400, 427, "KY"),
    (430, 459, "OH"), (460, 479, "IN"), (480, 499, "MI"), (500, 528, "IA"),
    (530, 549, "WI"), (550, 567, "MN"), (569, 569, "DC"), (570, 577, "SD"),
    (580, 588, "ND"), (590, 599, "MT"), (600, 629, "IL"), (630, 658, "MO"),
    (660, 679, "KS"), (680, 693, "NE"), (700, 714, "LA"), (716, 729, "AR"),
    (730, 732, "OK"), (733, 733, "TX"), (734, 749, "OK"), (750, 799, "TX"),
    (800, 816, "CO"), (820, 831, "WY"), (832, 838, "ID"), (840, 847, "UT"),
    (850, 865, "AZ"), (870, 884, "NM"), (885, 885, "TX"), (889, 898, "NV"),
    (900, 961, "CA"), (967, 968, "HI"), (970, 979, "OR"), (980, 994, "WA"),
    (995, 999, "AK"),
]
STATES = sorted({s for _, _, s in _RANGES})

CARD_MAX_CHARS = 150      # what fits on the shop's printed gift tag
LEAD_DAYS = 5             # business days the shop needs to pack and ship

# Header names people actually use in their spreadsheets -> our field names
_HEADER_ALIASES = {
    "name": ["name", "recipient", "recipient name", "full name", "to"],
    "company": ["company", "company name", "business", "organization"],
    "address1": ["address", "address1", "address 1", "address line 1", "street", "street address"],
    "address2": ["address2", "address 2", "address line 2", "suite", "apt", "unit"],
    "city": ["city", "town"],
    "state": ["state", "st", "province"],
    "zip": ["zip", "zip code", "zipcode", "postal code", "postcode"],
    "message": ["message", "gift message", "tag message", "card message", "note", "gift note"],
}
FIELDS = list(_HEADER_ALIASES)


def zip_state(zip_code: str) -> str | None:
    if not re.fullmatch(r"\d{5}(-\d{4})?", zip_code or ""):
        return None
    p = int(zip_code[:3])
    for lo, hi, st in _RANGES:
        if lo <= p <= hi:
            return st
    return None


def parse_csv(text: str) -> list[dict]:
    """Read a recipient CSV with whatever headers the customer used."""
    reader = csv.reader(io.StringIO(text.lstrip("﻿")))
    rows = [r for r in reader if any(c.strip() for c in r)]
    if not rows:
        return []
    header = [h.strip().lower() for h in rows[0]]
    col = {}
    for field, aliases in _HEADER_ALIASES.items():
        for i, h in enumerate(header):
            if h in aliases and field not in col:
                col[field] = i
    out = []
    for r in rows[1:]:
        out.append({f: (r[col[f]].strip() if f in col and col[f] < len(r) else "") for f in FIELDS})
    return out


def check_row(row: dict) -> list[dict]:
    """Return a list of problems for one recipient row (empty list = ready)."""
    problems = []
    for f, label in (("name", "Name"), ("address1", "Street address"), ("city", "City"),
                     ("state", "State"), ("zip", "ZIP")):
        if not (row.get(f) or "").strip():
            problems.append({"field": f, "msg": f"{label} is missing"})
    state = (row.get("state") or "").strip().upper()
    z = (row.get("zip") or "").strip()
    if state and state not in STATES:
        problems.append({"field": "state", "msg": f"'{state}' is not a US state code"})
    if z:
        if re.fullmatch(r"\d{4}", z):
            problems.append({"field": "zip", "msg": f"ZIP lost its leading zero (spreadsheet)? Try 0{z}",
                             "fix": "0" + z})
        elif not re.fullmatch(r"\d{5}(-\d{4})?", z):
            problems.append({"field": "zip", "msg": f"'{z}' is not a valid ZIP"})
        elif state in STATES:
            zs = zip_state(z)
            if zs and zs != state:
                problems.append({"field": "zip", "msg": f"ZIP {z} is in {zs}, not {state}"})
    msg = row.get("message") or ""
    if len(msg) > CARD_MAX_CHARS:
        problems.append({"field": "message",
                         "msg": f"Tag message is {len(msg)} characters (card fits {CARD_MAX_CHARS})"})
    return problems


def _key(row: dict) -> tuple:
    norm = lambda s: re.sub(r"\W+", "", (s or "").lower())
    return (norm(row.get("name")), norm(row.get("address1")), (row.get("zip") or "")[:5])


def check_list(rows: list[dict]) -> list[dict]:
    """Check every row and flag duplicates. Returns rows with 'problems'."""
    seen = {}
    result = []
    for i, row in enumerate(rows):
        clean = {f: (row.get(f) or "").strip() for f in FIELDS}
        clean["state"] = clean["state"].upper()
        problems = check_row(clean)
        k = _key(clean)
        if k[0] and k[1]:
            if k in seen:
                problems.append({"field": "name", "msg": f"Duplicate of row {seen[k] + 1}"})
            else:
                seen[k] = i
        result.append({**clean, "row": i + 1, "problems": problems})
    return result


def add_business_days(start: date, n: int) -> date:
    d = start
    while n > 0:
        d += timedelta(days=1)
        if d.weekday() < 5:
            n -= 1
    return d


def earliest_delivery(today: date | None = None) -> date:
    return add_business_days(today or date.today(), LEAD_DAYS)


def discount_rate(count: int) -> float:
    if count >= 50:
        return 0.20
    if count >= 25:
        return 0.15
    if count >= 10:
        return 0.10
    return 0.0


def quote(unit_price: float, count: int, shipping_each: float) -> dict:
    rate = discount_rate(count)
    subtotal = round(unit_price * count, 2)
    discount = round(subtotal * rate, 2)
    shipping = round(shipping_each * count, 2)
    return {"count": count, "unit_price": unit_price, "subtotal": subtotal,
            "discount_rate": rate, "discount": discount, "shipping": shipping,
            "total": round(subtotal - discount + shipping, 2)}
