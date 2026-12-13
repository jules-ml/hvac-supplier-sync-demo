"""Streamlit demo: supplier price lists -> clean Shopify catalog.

Deploy the same way as the ClearTide demo (Streamlit Community Cloud,
point it at this repo / app.py). Sample data is synthetic HVAC parts;
upload real supplier CSVs with the same headers to run it live.
"""
from pathlib import Path

import pandas as pd
import streamlit as st

from pipeline import run_sync

HERE = Path(__file__).parent
st.set_page_config(page_title="HVAC Supplier Sync", layout="wide")
st.title("HVAC Supplier Sync")
st.caption("Messy supplier price lists in. One clean, priced, Shopify-ready "
           "catalog out — with every decision logged and nothing invented.")

margin = st.sidebar.slider("Markup on dealer cost (%)", 0, 100, 35)
st.sidebar.markdown("**Rules that never bend**\n"
                    "- Same part, two suppliers = one listing\n"
                    "- Missing cost = held, never guessed\n"
                    "- Discontinued = held out\n"
                    "- Cheapest in-stock source wins")

uploads = {}
for name in ("Supplier A", "Supplier B"):
    f = st.sidebar.file_uploader(f"{name} CSV (optional)", type="csv", key=name)
    uploads[name] = (pd.read_csv(f, dtype=str) if f else
                     pd.read_csv(HERE / f"data/{name.lower().replace(' ', '_')}.csv", dtype=str))

if st.button("Run sync", type="primary"):
    r = run_sync(uploads, margin_pct=margin)
    c = st.columns(5)
    c[0].metric("Supplier rows in", r.stats["supplier_rows_in"])
    c[1].metric("Products synced", r.stats["products_synced"])
    c[2].metric("Duplicates prevented", r.stats["duplicates_prevented"])
    c[3].metric("Held for review", r.stats["exceptions_held"])
    c[4].metric("Out of stock (listed at 0)", r.stats["out_of_stock_listed"])
    rejected = r.stats.get(
        "rows_rejected",
        r.stats["supplier_rows_in"] - r.stats["products_synced"]
        - r.stats["duplicates_prevented"])
    spread_flags = r.stats.get(
        "price_spread_flags", r.stats["exceptions_held"] - rejected)
    st.caption(
        f"Reconciles: {r.stats['supplier_rows_in']} rows in = "
        f"{r.stats['products_synced']} synced + "
        f"{r.stats['duplicates_prevented']} duplicates superseded + "
        f"{rejected} rejected. "
        f"Held for review ({r.stats['exceptions_held']}) = "
        f"{rejected} rejected + "
        f"{spread_flags} price-spread flag(s) on "
        f"superseded duplicates.")

    tab1, tab2, tab3, tab4 = st.tabs(
        ["Clean catalog", "Exceptions — human review", "Audit log", "Shopify export"])
    with tab1:
        st.dataframe(r.catalog, use_container_width=True)
    with tab2:
        st.dataframe(r.exceptions, use_container_width=True)
    with tab3:
        st.dataframe(r.audit, use_container_width=True)
    with tab4:
        st.dataframe(r.shopify, use_container_width=True)
        st.download_button("Download Shopify import CSV",
                           r.shopify.to_csv(index=False),
                           "shopify_import.csv", "text/csv")
else:
    st.info("Sample supplier files are loaded. Hit **Run sync** — then try "
            "changing the markup and running it again.")
