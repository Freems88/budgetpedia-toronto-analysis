"""Program and service names across years, matched by upstream's approved codes.

Upstream's mappings/codes.programs.csv gives every published program name a code that follows the City's
unit through renames; a unit that is created, split or merged gets a new code. mappings/program-scope-changes.csv
lists the services that moved from one unit to another, so that a program's change isn't mistaken for growth or cuts.
mappings/codes.services.csv does the same for the services inside a program. A code follows the name, not
what the service holds. All are upstream's judgements. This module applies approved rows only and matches nothing itself.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from . import caveats


def _approved(repo: Path, name: str) -> pd.DataFrame:
    t = pd.read_csv(repo / "mappings" / name, dtype=str, keep_default_na=False, encoding="utf-8")
    return t[t["status"].str.startswith("approved")]


def codes(repo: Path) -> dict[tuple[int, str], str]:
    """(year, published name) -> program code."""
    out: dict[tuple[int, str], str] = {}
    for r in _approved(repo, "codes.programs.csv").itertuples():
        for y in caveats.years(r.years):
            key = (y, r.published_name.strip())
            if out.get(key, r.code) != r.code:
                raise ValueError(f"codes.programs.csv: {key} has two codes, {out[key]} and {r.code}.")
            out[key] = r.code
    return out


def names(repo: Path) -> dict[str, str]:
    """Program code -> the name to show: upstream's display name for the latest year the code is used."""
    t = _approved(repo, "codes.programs.csv")
    t = t.assign(last=t["years"].map(lambda s: max(caveats.years(s))))
    return t.sort_values("last").groupby("code")["display_name"].last().to_dict()


def apply(rows: pd.DataFrame, repo: Path) -> pd.DataFrame:
    """Add program_code and program_canonical. A name with no approved code keeps its own name and an empty code."""
    code, name = codes(repo), names(repo)
    out = rows.copy()
    out["program_code"] = [code.get(k, "") for k in zip(out["year"], out["program"])]
    out["program_canonical"] = out["program_code"].map(name).fillna(out["program"])
    missing = out.loc[out["program_code"] == "", ["year", "program"]].drop_duplicates()
    for m in missing.itertuples():
        print(f"crosswalk: {m.year} '{m.program}' has no approved program code upstream; it isn't matched to other years.")
    twice = out.groupby(["year", "program_canonical"])["program"].nunique()
    if (twice > 1).any():
        raise ValueError(f"crosswalk: two programs in one year share a name to show: {list(twice[twice > 1].index)}")
    return out


def services(rows: pd.DataFrame, repo: Path) -> pd.DataFrame:
    """Add service_name: the service's latest name inside its program, by upstream's approved service codes.

    Needs program_code and program_canonical (see `apply`). A service that moved to another program keeps a
    line in each, because a program's services have to add up to that program. A service with no approved
    code keeps its own name in each year."""
    code: dict[tuple[int, str, str], str] = {}
    name: dict[tuple[str, str], tuple[int, str]] = {}
    used = {(y, p, s.strip()) for y, p, s in rows[["year", "program_code", "service"]].drop_duplicates().itertuples(index=False)}
    for r in _approved(repo, "codes.services.csv").itertuples():
        for y in caveats.years(r.years):
            # Our rows already carry upstream's display labels, so a code answers to both names.
            for n in {r.published_name.strip(), r.display_name.strip()}:
                key = (y, r.program_code, n)
                if key not in used:
                    continue
                if code.get(key, r.code) != r.code:
                    raise ValueError(f"codes.services.csv: {key} has two codes, {code[key]} and {r.code}.")
                code[key] = r.code
                name[(r.program_code, r.code)] = max(name.get((r.program_code, r.code), (0, "")), (y, r.display_name.strip()))
    out = rows.copy()
    keys = list(zip(out["year"], out["program_code"], out["service"].str.strip()))
    for y, p, s in sorted(set(keys) - set(code)):
        print(f"crosswalk: {y} service '{s}' ({p}) has no approved service code upstream; it isn't matched to other years.")
    out["service_code"] = [code.get(k, "") for k in keys]
    out["service_name"] = [name[(k[1], code[k])][1] if k in code else k[2] for k in keys]
    # Two services that share a name to show would be added together, so stop instead.
    twice = out[out["service_code"] != ""].groupby(["program_canonical", "service_name"])["service_code"].nunique()
    if (twice > 1).any():
        raise ValueError(f"crosswalk: two services in one program share a name to show: {list(twice[twice > 1].index)}")
    return out


def moves(repo: Path, nrows: pd.DataFrame) -> list[dict]:
    """Services that moved between programs, with the expenses that arrived in the new program that year.

    The moves are upstream's; it keeps no amounts, so they are looked up here. Its list is by service name,
    and some services moved only in part: `partly` is true when the program it left still budgets for it.
    A move that brought no money to speak of (under $50,000) is left out."""
    e = nrows[(nrows["adj_type"] == "expense") & (nrows["group"] != "Internal charges")]
    spent = e.assign(service=e["service"].str.strip()).groupby(["year", "program_code", "service"])["value"].sum()
    name, have = names(repo), set(nrows["year"])
    out = []
    for r in _approved(repo, "program-scope-changes.csv").itertuples():
        y, service = int(r.year), r.service.strip()
        came = spent.get((y, r.to_code, service), 0)
        if y in have and abs(came) >= 5e4:
            out.append({"year": y, "service": service, "from": name[r.from_code], "to": name[r.to_code],
                        "nominal": round(float(came)), "partly": bool(abs(spent.get((y, r.from_code, service), 0)) >= 5e4)})
    return out
