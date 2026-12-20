"""Turn nominal dollars into comparable measures: constant dollars, per resident,
year-over-year change and shares. Every derived column carries a basis note so an
estimated price index or population can't pass as a published one."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from . import load


def _extend(series: pd.DataFrame, col: str, years: list[int], how: str) -> pd.DataFrame:
    """Statistics Canada tables lag the budget by a year. Fill missing years and mark them.

    how = "carry": repeat the last published value (default, conservative, clearly labelled).
    how = "none": leave missing; dependent measures come out blank.
    """
    s = series.set_index("year")[col]
    rows = []
    last_year = int(s.index.max())
    for y in years:
        if y in s.index:
            rows.append({"year": y, col: s[y], f"{col}_basis": "Statistics Canada"})
        elif how == "carry" and y > last_year:
            rows.append({"year": y, col: s[last_year], f"{col}_basis": f"ESTIMATE: {last_year} value carried forward"})
        else:
            rows.append({"year": y, col: float("nan"), f"{col}_basis": "missing"})
    return pd.DataFrame(rows)


def add_measures(df: pd.DataFrame, repo: Path, value_col: str = "value",
                 base_year: int | None = None, fill: str = "carry",
                 keys: list[str] | None = None) -> pd.DataFrame:
    """Add real (constant base-year dollars), per-capita and real-per-capita columns,
    plus year-over-year change within each series identified by `keys`."""
    years = sorted(df["year"].unique())
    cpi = _extend(load.price_index(repo), "cpi", years, fill)
    pop = _extend(load.population(repo), "population", years, fill)
    base_year = base_year or max(y for y in years if not cpi.set_index("year").loc[y, "cpi_basis"].startswith("ESTIMATE"))
    base_cpi = cpi.set_index("year").loc[base_year, "cpi"]

    out = df.merge(cpi, on="year", how="left").merge(pop, on="year", how="left")
    out["real"] = out[value_col] * base_cpi / out["cpi"]
    out["per_capita"] = out[value_col] / out["population"]
    out["real_per_capita"] = out["real"] / out["population"]
    out.attrs["real_base_year"] = base_year

    if keys:
        out = out.sort_values(keys + ["year"])
        g = out.groupby(keys, dropna=False)
        for c in (value_col, "real"):
            out[f"{c}_yoy_pct"] = g[c].pct_change(fill_method=None) * 100
    return out


def shares(df: pd.DataFrame, within: list[str], value_col: str = "value") -> pd.Series:
    """Each line's share of its parent total, e.g. within=["year", "item"]."""
    return df[value_col] / df.groupby(within)[value_col].transform("sum") * 100
