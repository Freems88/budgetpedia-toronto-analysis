"""Statement lines over time: the layer that is comparable today.

Upstream warns against comparing years line by line in the City's own categories. The
normalized statement's groups (Property tax and special levies, Direct service costs, ...) are the same
in every restated year, so this is where cross-year analysis starts.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from .. import caveats, load, measures

KEYS = ["section", "item", "group"]


def build(repo: Path, years: list[int], base_year: int | None = None) -> pd.DataFrame:
    stmt = load.statements(repo, years)
    panel = measures.add_measures(stmt, repo, base_year=base_year, keys=KEYS)
    # Shares: each group within its item (e.g. Property tax and special levies within Revenues).
    groups = panel["level"] == "group"
    panel.loc[groups, "share_of_item_pct"] = measures.shares(panel[groups], ["year", "item"])
    # Lines that don't exist in every year are flagged, not silently zero-filled.
    n_years = panel["year"].nunique()
    present = panel.groupby(KEYS, dropna=False)["year"].transform("nunique")
    panel["in_all_years"] = present == n_years
    panel = caveats.attach(panel)
    order = panel.groupby(KEYS, dropna=False)["line_no"].transform("min")
    panel = panel.assign(order=order)
    cols = ["year", "order", *KEYS, "level", "amount", "value", "rows", "real", "per_capita", "real_per_capita",
            "value_yoy_pct", "real_yoy_pct", "share_of_item_pct", "in_all_years",
            "cpi", "cpi_basis", "population", "population_basis", "caveats", "produced_on"]
    out = panel[cols].sort_values(["year", "order"]).reset_index(drop=True)
    out.attrs["real_base_year"] = panel.attrs.get("real_base_year")
    return out


def wide(panel: pd.DataFrame, measure: str = "real_per_capita") -> pd.DataFrame:
    """One row per statement line, one column per year. Handy for a quick read or a chart."""
    return panel.pivot_table(index=KEYS, columns="year", values=measure, aggfunc="sum", dropna=False)
