"""Parking tickets as a whole, from the table on each of upstream's yearly pages.

The detailed budget has no program for parking tickets, so no rows can be added up. Upstream's pages
(docs/{year}-budget-restated.md, "Parking tags as a whole") bring together the City's own figures. This
module reads those tables and works nothing out: a year is left out, and the build says so, when its
table can't be read or its own subtraction doesn't hold.

registry/parking-notes.csv adds what a reader needs to compare the years.
"""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from . import config

HEADING = "### Parking tags as a whole"
# How each line of upstream's tables starts, and our name for it. 2019 and 2020 use other words for the costs.
LINES = {
    "Toronto Police Service Parking Enforcement Unit": "police", "Payments to the Province": "province",
    "Costs": "costs", "Enforcement and operations": "costs", "Revenue less costs and support": "after_support",
    "Revenue less costs": "left", "Difference": "left", "Revenue": "revenue",
    "Support from other City programs": "support",
}
_AMOUNT = re.compile(r"^[−-]?[\d,]+(\.\d+)?$")


def _table(text: str) -> dict:
    """The first table under the heading, in $ millions, by our names."""
    out, scale = {}, None
    for line in text.split(HEADING, 1)[1].splitlines()[1:] if HEADING in text else []:
        if line.startswith("#") or (scale and not line.startswith("|")):
            break
        if not line.startswith("|"):
            continue
        if scale is None:
            scale = 1000 if "$ thousands" in line else 1 if "$ millions" in line else None
            if scale is None:
                break
            continue
        cells = [c.strip().strip("*") for c in line.strip("|").split("|")]
        name = next((v for k, v in LINES.items() if cells[0].startswith(k)), None)
        if name and _AMOUNT.match(cells[1]):
            out[name] = float(cells[1].replace(",", "").replace("−", "-")) / scale
    return out


def build(repo: Path, years: list[int], factors: pd.DataFrame, base: int) -> list[dict]:
    """One row per year and part, in dollars. `factors` has cpi, pop and est by year."""
    notes = pd.read_csv(config.REGISTRY / "parking-notes.csv", dtype=str, keep_default_na=False,
                        encoding="utf-8").set_index("year")
    rows = []
    for y in years:
        t = _table((repo / "docs" / f"{y}-budget-restated.md").read_text(encoding="utf-8"))
        if not {"revenue", "costs", "left"} <= set(t) or abs(t["revenue"] - t["costs"] - t["left"]) > 0.151:
            print(f"parking: {y} left out, because upstream's table can't be read or doesn't add up: {t}")
            continue
        n = notes.loc[str(y)] if str(y) in notes.index else {"costs_include_support": "", "note": ""}
        for part, v in t.items():
            real = v * 1e6 * factors.loc[base, "cpi"] / factors.loc[y, "cpi"]
            rows.append({"year": int(y), "part": part, "nominal": round(v * 1e6), "real": round(real),
                         "real_per_resident": round(real / factors.loc[y, "pop"], 2),
                         "estimated_real": bool(factors.loc[y, "est"]),
                         "costs_include_support": n["costs_include_support"] == "yes", "note": n["note"]})
    return rows
