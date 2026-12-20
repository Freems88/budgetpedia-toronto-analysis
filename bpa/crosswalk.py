"""Program names across years.

Upstream rule: a name mapping is a judgement, kept in its own table with a reason and
source, separating pure renames from reorganizations. So this module does two things:

1. `propose()` writes candidates to out/ for a person to review. It never approves anything.
   - identical label in several years: no mapping needed (identity).
   - labels that differ only in case, '&' vs 'and', punctuation or spacing: "spelling" candidates.
   - everything else that doesn't span all years: "needs review" (possible reorganization).
2. `apply()` maps rows using registry/program-crosswalk.csv, and only rows whose
   status starts with "approved", unless allow_proposed=True (exploratory; outputs are marked).
"""
from __future__ import annotations

import re

import pandas as pd

from . import config

CROSSWALK_COLUMNS = ["label", "canonical", "kind", "years", "status", "reason", "source"]


def _spelling_key(label: str) -> str:
    s = label.casefold().replace("&", " and ")
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def propose(working: pd.DataFrame) -> pd.DataFrame:
    all_years = sorted(working["year"].unique())
    labels = (working.assign(program=working["program"].str.strip())
              .groupby("program")["year"].agg(lambda s: sorted(set(s))).reset_index())
    labels["key"] = labels["program"].map(_spelling_key)

    out = []
    for key, grp in labels.groupby("key"):
        # Canonical = the label used most recently; ties go to the one used in more years.
        canon = grp.sort_values(by=["year"], key=lambda c: c.map(lambda ys: (max(ys), len(ys)))).iloc[-1]["program"]
        for _, r in grp.iterrows():
            years = r["year"]
            if len(grp) > 1:
                kind, status = "spelling", "proposed"
                reason = f"Same name apart from case, '&'/'and', punctuation or spacing as '{canon}'."
            elif years == all_years:
                kind, status, reason = "identity", "identity", "Same label in every year."
            else:
                kind, status = "unmatched", "needs review"
                reason = "Label not in every year and no spelling match: a rename, a reorganization, or a real start/end."
            out.append({
                "label": r["program"], "canonical": canon, "kind": kind,
                "years": ";".join(map(str, years)), "status": status, "reason": reason,
                "source": "working/{year}.operating-budget.csv, program column",
            })
    return pd.DataFrame(out, columns=CROSSWALK_COLUMNS).sort_values(["kind", "canonical", "label"])


def approved_table() -> pd.DataFrame:
    path = config.REGISTRY / "program-crosswalk.csv"
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    missing = [c for c in CROSSWALK_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"{path.name}: missing columns {missing}")
    return df


def apply(rows: pd.DataFrame, proposed: pd.DataFrame | None = None, allow_proposed: bool = False) -> pd.DataFrame:
    """Add program_canonical and program_mapping_status to rows. Unmapped labels map to themselves."""
    table = approved_table()
    usable = table[table["status"].str.startswith("approved")]
    if allow_proposed and proposed is not None:
        extra = proposed[proposed["status"] == "proposed"]
        extra = extra[~extra["label"].isin(usable["label"])]
        usable = pd.concat([usable, extra], ignore_index=True)
    m = usable.set_index("label")
    out = rows.copy()
    out["program_canonical"] = out["program"].map(m["canonical"]).fillna(out["program"])
    out["program_mapping_status"] = out["program"].map(m["status"]).fillna("unmapped")
    return out
