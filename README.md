# Corporate Gift Order Portal for Gift Shops (bulk gift orders to multiple addresses)

**One order link for corporate and team gift orders.** A company buyer picks a gift box, uploads the recipient spreadsheet (names, addresses, gift-tag messages), fixes the rows the portal flags, and sends the order. The gift shop sees every corporate order on one live dashboard, with printable gift tags and a shipping CSV.

Open-source demo web app (React + FastAPI). The shop "Bluebonnet Gift Co.", every company, person and address in this repo is **fictional sample data**.

![Demo video thumbnail](docs/corporate-gift-order-portal-thumbnail.jpg)

Demo video (29.5 s, real run): [docs/corporate-gift-order-portal-demo.mp4](docs/corporate-gift-order-portal-demo.mp4)

## Who has this problem

Owners of **US gift shops, gift-box companies, bakeries and chocolatiers** that sell corporate and holiday gifts. In December, companies send them client and employee gift lists, and those orders arrive through every channel at once:

- Orders come in through Instagram DMs, emails, texts and phone calls, so the order details (items, gift-tag text, last year's list) end up spread across channels.
- The recipient list is a spreadsheet the buyer made: Excel drops the leading zero from ZIP codes like 02116, a ZIP does not match the state, the same client is listed twice, a tag message is too long for the card.
- The shop finds these problems while packing, then has to email the buyer, wait, and re-type the corrections.
- Repeat buyers ask "can you send the same gifts as last year?" and the shop has to dig through last year's email.

## What this portal does

1. **One order link** for company buyers: company details, pick the gift box.
2. **Upload the recipient spreadsheet as-is.** Any column names work ("Recipient Name", "Street Address", "Zip Code", "Gift Message"...).
3. **Every row is checked before the order reaches the shop:**
   - missing name / street / city / state / ZIP
   - ZIP that lost its leading zero in Excel (one-click fix: `2116` -> `02116`)
   - ZIP that does not match the state (`78701` is in TX, not TN)
   - duplicate recipients
   - gift-tag message longer than the card fits (150 characters by default)
   - delivery date earlier than the shop's lead time (5 business days)
4. **Live quote:** team discount (10% for 10+, 15% for 25+, 20% for 50+ gifts) and shipping per address. The order cannot be sent until every row is ready.
5. **Reorder last year's list** with the buyer's email.
6. **Shop dashboard** (updates every second): open orders, gifts to pack, order value, status (new / confirmed / packed / shipped), **printable gift tags** and a **shipping CSV** per order.
7. **Email orders too:** an n8n workflow reads a CSV attached to an order email, posts it to the portal, and emails the buyer either a confirmation or the exact rows to fix.

| Flagged rows | Shop dashboard | Gift tags |
|---|---|---|
| ![Flagged rows](docs/screenshot-flagged-rows.png) | ![Dashboard](docs/screenshot-dashboard.png) | ![Gift tags](docs/screenshot-gift-tags.png) |

## How it works

```
Company buyer --(order link: CSV upload)--> FastAPI /api/parse-csv  -> row checks
                                            FastAPI /api/orders     -> SQLite
Order email + CSV --> n8n --> /api/inbound -> same checks -> SQLite
Shop dashboard (React) <-- /api/orders (polls every 1 s)
                           /api/orders/{id}/tags          printable gift tags
                           /api/orders/{id}/shipping.csv  for the shipping tool
```

- `backend/validation.py` - CSV header mapping, row checks (ZIP-prefix to state table), duplicates, lead time, volume-discount quote
- `backend/app.py` - FastAPI API + serves the built React app
- `backend/seed.py` - fictional demo data
- `web/` - React (Vite) app: `#/` order page for buyers, `#/dashboard` for the shop
- `n8n/email-csv-order-to-portal.json` - n8n workflow template (Gmail trigger -> CSV -> portal -> confirmation or fix-request email). Template; not executed in the demo.
- `sample-data/ridgeway-recipients-2026.csv` - fictional 12-row list with 3 realistic problems

The ZIP check uses USPS 3-digit ZIP prefixes per state. It catches typos and Excel damage; it is not full address verification (a USPS/Smarty/EasyPost address API can be added for that).

## Run it

```bash
pip install -r requirements.txt
cd web && npm install && npm run build && cd ..
python -m backend.seed                         # fictional demo data
python -m uvicorn backend.app:app --port 8000
```

- Buyer order page: http://127.0.0.1:8000/
- Shop dashboard: http://127.0.0.1:8000/#/dashboard
- Try it: upload `sample-data/ridgeway-recipients-2026.csv`, or type `dana@ridgewaytitle.example` as the email and click "Reorder last year's list".

For development: `npm run dev` in `web/` (proxies `/api` to port 8000).

## Tests

```bash
python -m pytest -q backend
```

9 tests: messy CSV headers, the sample list flags exactly rows 4/7/10, ZIP/state checks, missing fields and long messages, discount maths, an order is rejected until rows are fixed, lead time, reorder, gift tags (HTML-escaped), shipping CSV, status changes and the n8n inbound endpoint.

## Demo video

`docs/corporate-gift-order-portal-demo.mp4` (1080x1350, 29.5 s) is a real Playwright run of this app: CSV upload -> 3 rows flagged -> fixed -> order sent -> live on the shop dashboard -> gift tags. In that run the order appeared on the dashboard 0.46 s after "Send" (the dashboard polls every second), and the server checked the 12-row CSV in 0.2 ms. Numbers are from that one demo run, not a benchmark.

## Ideas to extend

Stripe or Square payment link, Shopify/Square order sync, address verification API, ShipStation export, per-recipient gift choice, Google Sheets as the recipient source.

## Author

**Muhammad Madni** - AI automation, web and mobile app developer (React/Next.js, FastAPI, n8n, Flutter/React Native).

- Portfolio: https://madniautomates.com
- LinkedIn: https://www.linkedin.com/in/muhammad-madni-215929371/
- GitHub: https://github.com/Madni0

Need an order portal or automation like this for your business? Reach out on LinkedIn.

## License

MIT - see [LICENSE](LICENSE). Sample data is fictional.
