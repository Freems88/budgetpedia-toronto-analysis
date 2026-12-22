"""Bigger groups of programs: who runs them, and whether taxes or rates pay for them.

Both groupings are upstream's, keyed by its program codes and by year:
- mappings/program-organization.csv: agencies, City divisions by area, corporate accounts.
- mappings/filters.csv and program-filters.csv ("funding"): rate-supported or tax-supported.
Only approved rows are used, and nothing is grouped here.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from . import caveats, config, crosswalk, funds

RATE = "rate-supported"
UNGROUPED = "Not grouped yet"


class GroupError(RuntimeError):
    pass


def apply(nrows: pd.DataFrame, repo: Path) -> pd.DataFrame:
    """Add org_group, area, agency and funding to rows that already have a program_code."""
    org = {(y, r.program_code): (r.group, r.area, r.agency)
           for r in crosswalk._approved(repo, "program-organization.csv").itertuples() for y in caveats.years(r.years)}
    f = crosswalk._approved(repo, "filters.csv")
    default = f.loc[(f["filter"] == "funding") & (f["default"] == "yes"), "value"]
    if len(default) != 1:
        raise GroupError("filters.csv: expected one approved default value for the filter 'funding'.")
    p = crosswalk._approved(repo, "program-filters.csv")
    fund = {(y, r.program_code): r.value for r in p[p["filter"] == "funding"].itertuples() for y in caveats.years(r.years)}
    keys = list(zip(nrows["year"], nrows["program_code"]))
    out = nrows.copy()
    for i, col in enumerate(("org_group", "area", "agency")):
        out[col] = [org.get(k, (UNGROUPED, "", ""))[i] for k in keys]
    out["funding"] = [fund.get(k, default.iloc[0]) for k in keys]
    missing = out.loc[(out["org_group"] == UNGROUPED) & (out["value"] != 0), ["year", "program"]].drop_duplicates()
    for m in missing.itertuples():
        print(f"groups: {m.year} '{m.program}' isn't in upstream's program-organization.csv; shown as '{UNGROUPED}'.")
    return out


def _sums(g: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    """Revenues, expenses and charges between divisions. The charges cancel out city-wide but not inside a
    group (Toronto Water pays other divisions), so any group's surplus has to count them."""
    g = g[g["adj_type"].isin(["revenue", "expense"])]
    kind = g["adj_type"].where(g["group"] != "Internal charges", "charges")
    return g.assign(kind=kind).pivot_table(index=by, columns="kind", values="value", aggfunc="sum", fill_value=0) \
            .reindex(columns=["revenue", "expense", "charges"], fill_value=0).reset_index()


def surplus(grows: pd.DataFrame, st: pd.DataFrame, factors: pd.DataFrame, base: int) -> list[dict]:
    """The operating surplus by who makes it, every year: each rate-supported program, and all
    tax-supported programs and city-wide accounts together (empty program). Adds up to the statement (checked)."""
    s = _sums(grows.assign(who=grows["program_canonical"].where(grows["funding"] == RATE, "")), ["year", "funding", "who"])
    s["surplus"] = s["revenue"] - s["expense"] - s["charges"]
    want = st[(st["item"] == "Operating surplus") & (st["level"] == "item")].set_index("year")["value"]
    out = []
    for y, g in s.groupby("year"):
        if abs(g["surplus"].sum() - want[y]) > config.CENTS_TOLERANCE * 10:
            raise GroupError(f"surplus by funding: {y} parts are {g['surplus'].sum():,.2f}, the statement says {want[y]:,.2f}.")
        if not (g["funding"] == RATE).any():
            raise GroupError(f"surplus by funding: {y} has no '{RATE}' programs. Has upstream renamed the value?")
        f = factors.loc[y]
        for r in g.itertuples():
            real = r.surplus * factors.loc[base, "cpi"] / f["cpi"]
            out.append({"year": int(y), "funding": r.funding, "program": r.who, "nominal": round(r.surplus), "real": round(real),
                        "real_per_resident": round(real / f["pop"], 2), "estimated_real": bool(f["est"])})
    return out


def organization(grows: pd.DataFrame, year: int, factors: pd.DataFrame, base: int) -> list[dict]:
    """The latest year's programs with who runs them, their expenses and their own revenues.

    `unit` is the agency, or the City division's area. Charges between divisions are kept apart, as in the
    program table. Each amount comes in the page's three measures."""
    f = factors.loc[year]
    r = grows[grows["year"] == year]
    r = r.assign(corporate=r["service"].str.strip() == funds.CORPORATE)
    # A program is a city-wide account if upstream's grouping says so; the City's service column must agree.
    odd = r[(r["org_group"] == "Corporate accounts") != r["corporate"]]
    odd = odd[odd["value"].abs() > 0]["program_canonical"].unique()
    if len(odd):
        print(f"groups: {year} programs that are city-wide accounts in only one of upstream's grouping and the City's file: {list(odd)}.")
    out = []
    for x in _sums(r, ["org_group", "area", "agency", "funding", "program_canonical"]).itertuples():
        d = {"year": year, "org_group": x.org_group, "area": x.area, "unit": x.agency or x.area or x.org_group,
             "funding": x.funding, "program": x.program_canonical, "estimated_real": bool(f["est"])}
        for k in ("expense", "revenue", "charges"):
            v = getattr(x, k)
            real = v * factors.loc[base, "cpi"] / f["cpi"]
            d[k] = {"nominal": round(v), "real": round(real), "real_per_resident": round(real / f["pop"], 4)}
        if any(d[k]["nominal"] for k in ("expense", "revenue")):
            out.append(d)
    return out
