"""HVAC supplier price-list ingestion -> clean, Shopify-ready catalog.

The discipline, in one place:
  * every supplier file is mapped to one canonical schema (headers differ per supplier)
  * SKUs are normalized so the same part from two suppliers is ONE product, not two listings
  * a price is never invented: missing / zero / negative cost goes to the exception queue
  * when suppliers disagree, the cheapest in-stock source wins and the loser is logged
  * every decision lands in an audit log a human can read before anything syncs

Demo data is synthetic. Swap data/*.csv for a real supplier export and the same
rules run unchanged.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import pandas as pd

# Each supplier names the same fields differently. Map, don't rename by hand.
SUPPLIER_MAPS = {
    "Supplier A": {
        "sku": "Part #", "title": "Description", "brand": "Mfr",
        "cost": "Dealer Cost", "stock": "Qty Avail", "status": "Status",
    },
    "Supplier B": {
        "sku": "item_code", "title": "product_name", "brand": "brand_name",
        "cost": "wholesale_price", "stock": "inventory", "status": "availability",
    },
}


def normalize_sku(raw: object) -> str:
    """HN-4521, hn 4521 and HN4521 are the same part."""
    if raw is None or (isinstance(raw, float) and pd.isna(raw)):
        return ""
    return re.sub(r"[^A-Z0-9]", "", str(raw).upper())


def parse_money(raw: object) -> float | None:
    if raw is None or (isinstance(raw, float) and pd.isna(raw)):
        return None
    cleaned = re.sub(r"[^0-9.\-]", "", str(raw))
    try:
        return float(cleaned) if cleaned not in ("", "-", ".") else None
    except ValueError:
        return None


def parse_stock(raw: object) -> int | None:
    if raw is None or (isinstance(raw, float) and pd.isna(raw)):
        return None
    match = re.search(r"-?\d+", str(raw).replace(",", ""))
    return int(match.group()) if match else None


def clean_title(raw: object) -> str:
    title = re.sub(r"\s+", " ", str(raw)).strip()
    return title.title() if title.isupper() else title


@dataclass
class SyncResult:
    catalog: pd.DataFrame          # one row per product, ready to price
    shopify: pd.DataFrame          # Shopify product-import shape
    exceptions: pd.DataFrame       # rows a human must look at; never auto-synced
    audit: pd.DataFrame            # every decision, with the reason
    stats: dict = field(default_factory=dict)


def _canonical(df: pd.DataFrame, supplier: str) -> pd.DataFrame:
    mapping = SUPPLIER_MAPS[supplier]
    out = pd.DataFrame({field_: df[col] for field_, col in mapping.items()})
    out["supplier"] = supplier
    out["sku"] = out["sku"].map(normalize_sku)
    out["title"] = out["title"].map(clean_title)
    out["brand"] = out["brand"].astype(str).str.strip().str.title()
    out["cost"] = out["cost"].map(parse_money)
    out["stock"] = out["stock"].map(parse_stock)
    out["status"] = out["status"].astype(str).str.strip().str.lower()
    return out


def run_sync(frames: dict[str, pd.DataFrame], margin_pct: float = 35.0) -> SyncResult:
    rows = pd.concat([_canonical(df, name) for name, df in frames.items()],
                     ignore_index=True)
    audit, exceptions, keep = [], [], []

    def log(row, action, reason):
        audit.append({"sku": row["sku"], "supplier": row["supplier"],
                      "action": action, "reason": reason})

    def reject(row, reason):
        exceptions.append({**row.to_dict(), "exception": reason})
        log(row, "EXCEPTION", reason)

    for _, row in rows.iterrows():
        if not row["sku"]:
            reject(row, "Missing SKU — cannot match or list safely")
        elif row["status"] in ("discontinued", "obsolete", "inactive"):
            reject(row, "Discontinued at supplier — held out of catalog")
        elif row["cost"] is None or pd.isna(row["cost"]) or row["cost"] <= 0:
            reject(row, "Missing/invalid cost — price never invented")
        elif not row["title"] or row["title"].lower() == "nan":
            reject(row, "Missing product title")
        elif row["stock"] is None or pd.isna(row["stock"]):
            reject(row, "Stock unreadable — held until supplier confirms")
        else:
            keep.append(row)

    clean = pd.DataFrame(keep)
    winners = []
    if not clean.empty:
        for sku, group in clean.groupby("sku"):
            # Cheapest in-stock source wins; if all are out, cheapest overall
            # still lists at zero inventory rather than vanishing silently.
            in_stock = group[group["stock"] > 0]
            pool = in_stock if not in_stock.empty else group
            winner = pool.sort_values(["cost", "supplier"]).iloc[0]
            winners.append(winner)
            for _, loser in group.iterrows():
                if loser["supplier"] == winner["supplier"] and loser["cost"] == winner["cost"]:
                    log(loser, "SYNC", f"Chosen source at ${winner['cost']:.2f}")
                else:
                    spread = (loser["cost"] / winner["cost"] - 1) * 100
                    log(loser, "SUPERSEDED",
                        f"Same part from {winner['supplier']} at ${winner['cost']:.2f} "
                        f"({spread:.0f}% cheaper) — duplicate listing prevented")
                    if spread > 25:
                        exceptions.append({**loser.to_dict(),
                            "exception": f"Supplier price spread {spread:.0f}% — verify before trusting either"})

    catalog = pd.DataFrame(winners)
    if not catalog.empty:
        catalog = catalog.sort_values("sku").reset_index(drop=True)
        catalog["price"] = (catalog["cost"] * (1 + margin_pct / 100)).round(2)
        catalog["margin_pct"] = margin_pct
        catalog = catalog[["sku", "title", "brand", "supplier", "cost",
                           "price", "margin_pct", "stock", "status"]]

    shopify = pd.DataFrame({
        "Handle": catalog["sku"].str.lower() if not catalog.empty else [],
        "Title": catalog.get("title", []),
        "Vendor": catalog.get("brand", []),
        "Variant SKU": catalog.get("sku", []),
        "Variant Price": catalog.get("price", []),
        "Variant Inventory Qty": catalog.get("stock", []),
        "Status": "active",
    })

    exc = pd.DataFrame(exceptions)
    rejected = int(sum(1 for a in audit if a["action"] == "EXCEPTION"))
    stats = {
        "supplier_rows_in": int(len(rows)),
        "products_synced": int(len(catalog)),
        "duplicates_prevented": int(sum(1 for a in audit if a["action"] == "SUPERSEDED")),
        # Rejected rows never sync. Price-spread flags are extra review
        # items on rows already counted as superseded duplicates, so
        # exceptions_held can exceed rows_rejected — see app caption.
        "rows_rejected": rejected,
        "price_spread_flags": int(len(exc) - rejected),
        "exceptions_held": int(len(exc)),
        "out_of_stock_listed": int((catalog["stock"] == 0).sum()) if not catalog.empty else 0,
    }
    return SyncResult(catalog, shopify, exc, pd.DataFrame(audit), stats)
