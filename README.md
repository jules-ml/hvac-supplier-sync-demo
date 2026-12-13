# HVAC Supplier Sync — demo for Zach (Snook HVAC)

Built Sat Dec 12, 2026, the night the pitch email went to Zach@snookhvac.com.
The email promised: *"I'm also building an HVAC-specific demo — supplier
price-list ingestion into a clean, synced catalog."* This is that demo.
**Nothing here has been sent to Zach.** It is ready for when he replies.

## What it proves (the 60-second walkthrough)

Two supplier files, deliberately messy the way real ones are: different
column names, `HN-4521` vs `hn4521` vs `CR 2210`, `$118.40` vs `121.99`,
`24 ea` vs `11`, a discontinued R22 line, a part with no cost, a part with
no SKU, unreadable stock.

Run it (`python run_demo.py`, or the Streamlit app) and it produces:

- **18 supplier rows in → 8 clean products synced**
- **6 duplicate listings prevented** — same part from both suppliers became
  one product, cheapest in-stock source won (e.g. Carrier fan motor:
  Supplier B $179.50 beats Supplier A $186.00)
- **4 rows rejected, never auto-synced** — missing cost (price is never
  invented), discontinued, unreadable stock, missing SKU. That reconciles:
  18 in = 8 synced + 6 duplicates superseded + 4 rejected. Held for
  review shows 5 because it adds one 44% supplier price-spread flag on a
  superseded duplicate, "verify before trusting either"
- **A full audit log** — every row, what happened to it, and why
- **A Shopify-import CSV** — handle, title, vendor, SKU, priced at your
  markup (35% default, slider in the app), inventory quantity

Outputs from the sample run are in `output/` so you can show the result
without running anything.

## Files

- `pipeline.py` — the rules (schema mapping, SKU normalization, exception
  queue, cheapest-in-stock wins, audit log). Pure logic, no UI.
- `app.py` — Streamlit front end: markup slider, optional CSV upload,
  catalog / exceptions / audit / Shopify-export tabs, download button.
- `data/supplier_a.csv`, `data/supplier_b.csv` — synthetic sample parts.
- `run_demo.py` — headless run, writes `output/*.csv`.
- `requirements.txt` — streamlit + pandas.

## Live

Deployed Dec 12, 2026 night and verified (Run sync: 18 in, 8 synced,
6 duplicates prevented, 4 rejected, 5 held for review incl. 1 price-spread flag):
https://hvac-supplier-sync-demo.streamlit.app/
Repo: https://github.com/jules-ml/hvac-supplier-sync-demo
Warm it up ~60 seconds before showing Zach, same as the ClearTide demo.

## Questions to ask Zach on the 15-minute call

1. How many suppliers, and how do their lists arrive — CSV, Excel, portal
   export, PDF? How often do prices change?
2. What breaks today: stale prices, duplicate products, wrong inventory,
   or products that never make it into Shopify at all?
3. Is there one master SKU list, or does each supplier's part number rule?
4. Pricing rule: flat markup, margin by category, or MAP/list-price based?
5. Who approves a price change before it goes live — or should it just sync?

## Follow-up email, ready if he replies (do not send unapproved)

> Zach — built the HVAC demo I mentioned, it's live here:
> https://hvac-supplier-sync-demo.streamlit.app/ (give it ~60 seconds to
> wake, then hit Run sync). Two messy supplier price lists go in, one
> clean priced catalog comes out, duplicates merged, anything sketchy
> held for review instead of synced blind, every decision logged.
> Happy to run it on one of your actual supplier files on our call so you
> see it on your parts, not sample data. — Giulio

## Honest limits (say these before he finds them)

- Sample data is synthetic; real supplier files will have uglier edge
  cases — that's what the exception queue is for.
- This demo exports a Shopify CSV; the production version writes through
  the Shopify API on a schedule, with the same audit log.
- It does not touch SEO (#2 on his post) — don't claim it.
