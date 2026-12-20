"""Programs over time, by statement group.

Gated on the crosswalk: a program is followed across years only through identical
labels or approved mappings. Until the crosswalk is reviewed, read this as
"programs whose name never changed", and use `continuous` to filter.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from .. import caveats, crosswalk, load, measures

KEYS = ["program_canonical", "adj_type", "line"]


def build(repo: Path, years: list[int], proposed: pd.DataFrame, allow_proposed: bool = False,
          base_year: int | None = None) -> pd.DataFrame:
    rows = load.rows(repo, years)
    rows = crosswalk.apply(rows, proposed, allow_proposed=allow_proposed)
    # Revenue and expense rows sit in a statement group; transfer rows in an adj_category.
    rows["line"] = rows["group"].where(rows["adj_type"] != "transfer", rows["adj_category"])
    agg = (rows.groupby(["year", *KEYS], dropna=False)
           .agg(value=("value", "sum"), amount=("amount", "sum"), rows=("amount", "size"),
                labels=("program", lambda s: ";".join(sorted(set(s)))),
                mapping_status=("program_mapping_status", lambda s: ";".join(sorted(set(s)))))
           .reset_index())
    panel = measures.add_measures(agg, repo, base_year=base_year, keys=KEYS)
    n_years = len(years)
    prog_years = panel.groupby("program_canonical")["year"].transform("nunique")
    panel["continuous"] = prog_years == n_years
    panel["exploratory"] = allow_proposed
    panel = caveats.attach(panel.rename(columns={"adj_type": "_t"}).assign(
        item=lambda d: d["_t"].map({"revenue": "Revenues", "expense": "Expenses", "transfer": "Internal transfers"}),
        group=lambda d: d["line"]), program_col="program_canonical").rename(columns={"_t": "adj_type"})
    return panel.drop(columns=["item", "group"]).sort_values(["program_canonical", "adj_type", "line", "year"])
