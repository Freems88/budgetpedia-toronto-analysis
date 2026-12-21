"""Open upstream decisions.

This project never decides anything that belongs to Budgetpedia's own restatement. Where
upstream hasn't settled something, the item goes in registry/pending-decisions.csv
(hand-kept) or comes out of the crosswalk proposer, and the public page leaves out or
annotates what it touches. When upstream settles it, delete the row and rebuild.
The build writes the list to out/open-decisions/ for our own reference.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from . import config


def pending() -> pd.DataFrame:
    return pd.read_csv(config.REGISTRY / "pending-decisions.csv", dtype=str, keep_default_na=False)


def write(out: Path, proposed: pd.DataFrame) -> None:
    d = out / "open-decisions"
    d.mkdir(parents=True, exist_ok=True)
    review = proposed[proposed["status"] != "identity"]
    review.to_csv(d / "program-crosswalk.proposed.csv", index=False)
    p = pending()
    p.to_csv(d / "pending-decisions.csv", index=False)

    lines = [
        "# Open upstream decisions",
        "",
        "Things Budgetpedia hasn't settled, which this analysis works around rather than decides.",
        "Until each is settled upstream, the public page leaves out or annotates what it touches",
        "(the `page_treatment` column). When upstream settles one, delete its row from",
        "`registry/pending-decisions.csv` (or add approved rows to `registry/program-crosswalk.csv`)",
        "and rebuild.",
        "",
    ]
    for r in p.itertuples():
        lines += [
            f"## {r.id}. {r.topic} ({r.years})",
            "",
            f"- **What's open:** {r.what_is_open}",
            f"- **Our working assumption:** {r.working_assumption}",
            f"- **On the page meanwhile:** {r.page_treatment}. Affects: {r.blocks}.",
            f"- **Public wording:** {r.public_text or '(not shown on the page)'}",
            f"- **Source:** {r.source}",
            "",
        ]
    counts = review["kind"].value_counts().to_dict()
    lines += [
        "## Program names to review",
        "",
        f"`program-crosswalk.proposed.csv` has {len(review)} labels: "
        + ", ".join(f"{v} {k}" for k, v in counts.items())
        + ". To approve one, copy its row to `registry/program-crosswalk.csv` and set `status` to "
          "`approved <date>, <upstream source>`. Mark a reorganization as `kind=reorganization`; splits need a rule that isn't built yet.",
        "",
    ]
    (d / "README.md").write_text("\n".join(lines), encoding="utf-8")
