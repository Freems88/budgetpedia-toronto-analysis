"""Rows whose label in the City's file doesn't say what the money is for, or where it comes from.

registry/vague-labels.csv lists the labels. Nothing is moved or re-sorted: this only adds up rows that
carry one of them. The first, "Other Expenses", has the same wording in every year's file, so it is
followed across years; the rest are for the latest year only.
"""
from __future__ import annotations

import pandas as pd

from . import config, funds

EVERY_YEAR = "other-expenses"


def build(nrows: pd.DataFrame, last: int, factors: pd.DataFrame, base: int) -> list[dict]:
    """One row per label, program and year. `factors` has cpi, pop and est by year. All amounts show positive."""
    rules = pd.read_csv(config.REGISTRY / "vague-labels.csv", dtype=str, keep_default_na=False, encoding="utf-8")
    item = nrows["commitment_item"].str.strip()
    corporate = nrows["service"].str.strip() == funds.CORPORATE
    rows = []
    for x in rules.itertuples():
        hit = pd.Series(True, index=nrows.index)
        for col in ("adj_type", "group", "adj_category"):
            if getattr(x, col):
                hit &= nrows[col] == getattr(x, col)
        if x.commitment_items:
            hit &= item.isin(x.commitment_items.split(";"))
        if x.key != EVERY_YEAR:
            hit &= nrows["year"] == last
        gone = sorted(({last} if x.key != EVERY_YEAR else set(nrows["year"])) - set(nrows.loc[hit, "year"]))
        if gone:
            print(f"vague-labels.csv: '{x.label}' matched no rows in {gone}.")
        sign = -1 if x.adj_category == "Contributions from reserves" else 1
        g = (nrows[hit].assign(corporate=corporate[hit])
             .groupby(["year", "program_canonical", "corporate"])["value"].sum() * sign)
        for (y, program, corp), v in g.items():
            if round(v) == 0:
                continue
            f = factors.loc[y]
            real = v * factors.loc[base, "cpi"] / f["cpi"]
            rows.append({"key": x.key, "label": x.label, "note": x.note, "year": int(y), "program": program,
                         "corporate": bool(corp), "nominal": round(float(v)), "real": round(float(real)),
                         "real_per_resident": round(float(real / f["pop"]), 4),
                         "per_resident": round(float(v / f["pop"]), 4), "estimated_real": bool(f["est"])})
    return rows
