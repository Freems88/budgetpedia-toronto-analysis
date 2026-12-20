"""Which years are fit for which use.

Status comes from two places:
- upstream facts the code can see (normalized output exists, spreadsheet revision published);
- registry/year-status.csv, kept by hand, for what the code can't see (reviewed or not,
  pending all-years updates). Update it when the upstream agenda changes.

Every analysis takes a `min_status` and drops years below it, and says which it dropped.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from . import config, load

# Ordered from least to most trustworthy.
LEVELS = ["raw only", "normalized", "reviewed", "published"]


def year_status(repo: Path) -> pd.DataFrame:
    working = set(load.working_years(repo))
    normalized = set(load.normalized_years(repo))
    published = set(load.published_revisions(repo)["year"].astype(int))
    manual = pd.read_csv(config.REGISTRY / "year-status.csv", dtype={"year": int}).set_index("year")

    out = []
    for y in sorted(working | normalized):
        if y in published:
            level = "published"
        elif y in normalized and manual.get("reviewed", pd.Series(dtype=str)).get(y) == "yes":
            level = "reviewed"
        elif y in normalized:
            level = "normalized"
        else:
            level = "raw only"
        out.append({
            "year": y,
            "level": level,
            "normalized": y in normalized,
            "published_spreadsheet": y in published,
            "note": manual["note"].get(y, "") if "note" in manual else "",
        })
    return pd.DataFrame(out)


def eligible_years(repo: Path, min_status: str = "normalized") -> tuple[list[int], pd.DataFrame]:
    st = year_status(repo)
    rank = {lvl: i for i, lvl in enumerate(LEVELS)}
    keep = st["level"].map(rank) >= rank[min_status]
    return st.loc[keep, "year"].tolist(), st.loc[~keep]
