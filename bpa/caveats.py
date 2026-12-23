"""Attach known caveats to any output line, so a figure never travels without its warning.

registry/caveats.csv: one row per caveat, with the years and the statement lines or
programs it touches. Empty match columns mean "any". A trailing ";" in match_group also
matches lines with no group, such as a total. match_service holds upstream's service codes, for
notes about a service: `for_service` finds them, and a caveat that names only services is never
attached to a statement line or a program. Seeded from upstream's
notes/known-data-problems.md and sessions/agenda.md; keep it in step with them.
"""
from __future__ import annotations

from functools import lru_cache

import pandas as pd

from . import config


def table() -> pd.DataFrame:
    return pd.read_csv(config.REGISTRY / "caveats.csv", dtype=str, keep_default_na=False)


def is_global(c) -> bool:
    return not any(c[k] for k in ("years", "match_item", "match_group", "match_program", "match_service"))


def global_caveats() -> pd.DataFrame:
    t = table()
    return t[t.apply(is_global, axis=1)]


def service_only(c) -> bool:
    return bool(c["match_service"]) and not any(c[k] for k in ("match_item", "match_group", "match_program"))


def for_service(code: str, year: int) -> list[str]:
    """Ids of the caveats that name this service code in this year."""
    return [c.caveat_id for c in _with_services().itertuples()
            if code in c.match_service.split(";") and (not c.years or year in years(c.years))] if code else []


@lru_cache(maxsize=1)
def _with_services() -> pd.DataFrame:
    t = table()
    return t[t["match_service"] != ""]


def years(spec: str) -> set[int]:
    out: set[int] = set()
    for part in filter(None, spec.split(";")):
        if "-" in part:
            a, b = part.split("-")
            out.update(range(int(a), int(b) + 1))
        else:
            out.add(int(part))
    return out


def attach(df: pd.DataFrame, item_col: str = "item", group_col: str = "group",
           program_col: str | None = None) -> pd.DataFrame:
    cav = table()
    ids = []
    for _, r in df.iterrows():
        hit = []
        for _, c in cav.iterrows():
            if service_only(c):
                continue
            if is_global(c):
                continue  # global caveats go in the report header, not on every line
            if c["years"] and r["year"] not in years(c["years"]):
                continue
            if c["match_item"] and r.get(item_col, "") not in c["match_item"].split(";"):
                continue
            if c["match_group"] and r.get(group_col, "") not in c["match_group"].split(";"):
                continue
            if c["match_program"]:
                if program_col is None:
                    # Statement lines have no program: show program caveats on subtotal lines only.
                    if r.get(group_col, ""):
                        continue
                elif r.get(program_col, "") not in c["match_program"].split(";"):
                    continue
            hit.append(c["caveat_id"])
        ids.append(";".join(hit))
    out = df.copy()
    out["caveats"] = ids
    return out
