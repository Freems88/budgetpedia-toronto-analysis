"""Where the upstream repo is, and the few constants the analysis relies on.

The analysis never writes to the upstream repo. It reads its `output/`, `working/`,
`data/summaries/` and `data/products/revisions.csv`, and writes only to `out/` here.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REGISTRY = ROOT / "registry"
OUT = ROOT / "out"

# Columns that upstream promises in each file. If upstream changes the schema, the
# loaders fail loudly here instead of producing quietly wrong numbers.
ROW_COLUMNS = [
    "year", "source_file", "source_sheet", "source_row", "program", "service", "activity",
    "expense_revenue", "category", "sub_category", "commitment_item", "amount", "row_kind",
    "entry_id", "entry_line", "rule_id", "group_rule_id", "adj_type", "adj_category",
    "group", "is_offset", "flag", "produced_on",
]
STATEMENT_COLUMNS = ["section", "item", "group", "amount", "rows", "statement_base", "produced_on"]
WORKING_COLUMNS = [
    "year", "source_file", "source_sheet", "source_row", "program", "service", "activity",
    "expense_revenue", "category", "sub_category", "commitment_item", "amount",
]

# Statement lines that the page or the code looks up by name. Each must be in every year, so the
# build stops when upstream renames one. Add a name here when new code starts to rely on it.
# (Names in registry/caveats.csv and full line ids in site/index.html are checked without being listed.)
LINE_NAMES = [
    "Revenues", "Expenses", "Operating surplus", "Balance",
    "Property tax and special levies", "Federal support", "Provincial support", "User fees and licences",
    "All other revenue", "Internal charges",
    "Contributions to reserves", "Contributions from reserves", "Net reserves", "To capital",
    "Debt principal", "Net internal transfers",
]

# Upstream sign convention: expenses positive, revenues negative, a balanced year sums to 0.
# The analysis keeps `amount` as published and adds `value` with revenues made positive.
REVENUE_SIGN = -1

# Tolerance when checking that statement lines equal the sum of their rows.
CENTS_TOLERANCE = 1.00


def upstream_repo(explicit: str | os.PathLike | None = None) -> Path:
    """Resolve the budgetpedia-toronto checkout: argument, then $BUDGETPEDIA_REPO, then ./upstream."""
    candidates = [explicit, os.environ.get("BUDGETPEDIA_REPO"), ROOT / "upstream"]
    for c in candidates:
        if c and (Path(c) / "output").is_dir():
            return Path(c).resolve()
    raise FileNotFoundError(
        "Can't find the budgetpedia-toronto repo. Pass --repo PATH or set BUDGETPEDIA_REPO."
    )


def upstream_commit(repo: Path) -> str:
    """The upstream commit the analysis was run against, so every output is traceable."""
    try:
        return subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "--short", "HEAD"],
            capture_output=True, text=True, check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
