"""Contract checks between the analysis and upstream.

Run before any analysis. They don't re-review upstream's mappings; they confirm that what we
read is internally consistent, so a half-finished upstream run can't slip into a chart.
"""
from __future__ import annotations

import pandas as pd

from . import config


def statement_vs_rows(stmt: pd.DataFrame, rows: pd.DataFrame) -> pd.DataFrame:
    """Every statement group line must equal the sum of its rows.

    Revenue and expense groups match rows on (adj_type, group). Internal-transfer items
    match transfer rows on adj_category. Balance must be ~0.
    """
    results = []
    for year, s in stmt.groupby("year"):
        r = rows[rows["year"] == year]
        by_group = r[r["adj_type"].isin(["revenue", "expense"])].groupby(["adj_type", "group"])["amount"].sum()
        by_transfer = r[r["adj_type"] == "transfer"].groupby("adj_category")["amount"].sum()
        for _, line in s.iterrows():
            if line["section"] == "Operating" and line["group"]:
                kind = "revenue" if line["item"] == "Revenues" else "expense"
                got = by_group.get((kind, line["group"]), 0.0)
            elif line["section"] == "Internal transfers" and not line["item"].startswith("Net "):
                got = by_transfer.get(line["item"], 0.0)
            elif line["section"] == "Balance":
                got = r["amount"].sum()
            else:
                continue  # subtotal lines are checked through their parts
            diff = round(got - line["amount"], 2)
            results.append({
                "year": year, "section": line["section"], "item": line["item"], "group": line["group"],
                "statement": line["amount"], "rows_sum": round(got, 2), "diff": diff,
                "ok": abs(diff) <= config.CENTS_TOLERANCE,
            })
    return pd.DataFrame(results)


def produced_on(rows: pd.DataFrame, stmt: pd.DataFrame) -> pd.DataFrame:
    """One produced_on date per year and file. A mismatch means a year was half re-run."""
    r = rows.groupby("year")["produced_on"].agg(lambda s: ";".join(sorted(set(s)))).rename("rows_produced_on")
    s = stmt.groupby("year")["produced_on"].agg(lambda s: ";".join(sorted(set(s)))).rename("statement_produced_on")
    out = pd.concat([r, s], axis=1).reset_index()
    out["ok"] = (out["rows_produced_on"] == out["statement_produced_on"]) & ~out["rows_produced_on"].str.contains(";")
    return out


def run_all(stmt: pd.DataFrame, rows: pd.DataFrame) -> tuple[bool, dict[str, pd.DataFrame]]:
    results = {
        "statement_vs_rows": statement_vs_rows(stmt, rows),
        "produced_on": produced_on(rows, stmt),
    }
    ok = all(df["ok"].all() for df in results.values())
    return ok, results
