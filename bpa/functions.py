"""What the money is for: expenses by kind of service, in every year upstream has grouped.

Upstream has two groupings (mappings/lens-groupings.csv, which names each one's file and whether it goes by service or
by program): one that follows toronto.ca's main menu and places each service, and Budgetpedia's own, which places whole
programs. Only approved rows are used, joined by upstream's codes, and nothing is grouped here. A service with no place in
a grouping is printed and shown as "Not grouped yet". Codes survive renames, so a group can be followed across years. In
Budgetpedia's groups, a service that moves to another program can change group.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from . import caveats, config, crosswalk

UNGROUPED = "Not grouped yet"
CORPORATE = "Corporate accounts"
# The column that holds the group to show, in each grouping's file.
GROUP_COLUMN = {"city": "city_category", "budgetpedia": "group"}
KEYS = ("service_code", "program_code")


class FunctionError(RuntimeError):
    pass


def _groupings(repo: Path) -> dict[str, tuple[str, str, pd.DataFrame]]:
    """Grouping -> its file's name, the code it goes by, and its approved rows, as upstream's list of groupings gives them."""
    out = {}
    for x in crosswalk._approved(repo, "lens-groupings.csv").itertuples():
        if x.lens != "functions":
            continue
        if x.grouping not in GROUP_COLUMN:
            print(f"functions: upstream has a new grouping, '{x.label}', which the page doesn't show.")
            continue
        if x.key not in KEYS:
            raise FunctionError(f"lens-groupings.csv: '{x.label}' goes by '{x.key}', which this build can't match.")
        t = crosswalk._approved(repo, x.lookup_file)
        if t.empty:
            raise FunctionError(f"{x.lookup_file}: no approved rows.")
        out[x.grouping] = (x.lookup_file, x.key, t)
    if set(out) != set(GROUP_COLUMN):
        raise FunctionError(f"lens-groupings.csv: no approved grouping for {sorted(set(GROUP_COLUMN) - set(out))}. Has upstream renamed it?")
    return out


def grouped_years(repo: Path, years: list[int]) -> list[int]:
    """The page years whose services upstream has grouped. A new budget can arrive before its groupings do."""
    have = set.intersection(*(set().union(*map(caveats.years, t["years"])) for _, _, t in _groupings(repo).values())) & set(years)
    if not have:
        raise FunctionError("No approved groupings of services for any page year.")
    if have != set(years):
        print(f"functions: upstream hasn't grouped the services of {sorted(set(years) - have)} yet; the page leaves them out.")
    return sorted(have)


def build(repo: Path, nrows: pd.DataFrame, years: list[int], st: pd.DataFrame, factors: pd.DataFrame, base: int) -> list[dict]:
    """One row per service and year: its program, its group in each grouping, and its expenses in the page's three measures.

    Needs program_code and service_code (see crosswalk). Charges between divisions stay out, as in the program table,
    and the rows add up to each year's statement expenses without them (checked).
    `notes` are the caveats that name the service in that year (match_service in registry/caveats.csv)."""
    groupings = _groupings(repo)
    return [r for y in years for r in _year(groupings, nrows, y, st, factors, base)]


def _year(groupings: dict, nrows: pd.DataFrame, year: int, st: pd.DataFrame, factors: pd.DataFrame, base: int) -> list[dict]:
    e = nrows[(nrows["year"] == year) & (nrows["adj_type"] == "expense") & (nrows["group"] != "Internal charges")]
    g = e.groupby(["service_code", "service_name", "program_code", "program_canonical"])["value"].sum().reset_index()

    s = st[(st["year"] == year) & (st["item"] == "Expenses")]
    want = s.loc[s["level"] == "item", "value"].sum() - s.loc[s["group"] == "Internal charges", "value"].sum()
    if abs(g["value"].sum() - want) > config.CENTS_TOLERANCE * 10:
        raise FunctionError(f"functions: {year} services are {g['value'].sum():,.2f}, the statement says {want:,.2f}.")

    place: dict[str, tuple[str, dict[str, str]]] = {}
    for k, (file, key, t) in groupings.items():
        t = t[t["years"].map(lambda v: year in caveats.years(v))]
        if t[key].duplicated().any():
            raise FunctionError(f"{file}: a {year} {key.replace('_', ' ')} is in two groups.")
        place[k] = (key, dict(zip(t[key], t[GROUP_COLUMN[k]].str.strip())))

    f = factors.loc[year]
    out = []
    for r in g[g["value"].round(0) != 0].itertuples():
        groups = {k: p.get(getattr(r, key), UNGROUPED) for k, (key, p) in place.items()}
        for k, v in groups.items():
            if v == UNGROUPED:
                print(f"functions: {year} '{r.service_name}' ({r.program_canonical}) has no place in upstream's '{k}' grouping.")
        real = r.value * factors.loc[base, "cpi"] / f["cpi"]
        out.append({"year": year, "code": r.service_code, "service": r.service_name, "program": r.program_canonical, "groups": groups,
                    "corporate": CORPORATE in groups.values(), "nominal": round(r.value), "real": round(real),
                    "real_per_resident": round(real / f["pop"], 4), "estimated_real": bool(f["est"]),
                    "notes": ";".join(caveats.for_service(r.service_code, year))})
    return sorted(out, key=lambda d: -d["nominal"])
