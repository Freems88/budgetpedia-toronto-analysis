"""Which reserve funds the City's corporate reserve draws come from, as upstream has traced them.

Upstream's data rows don't name a fund. Its yearly pages (docs/{year}-budget-restated.md) work out
what some corporate rows hold, in a table headed "What it holds". This module reads those tables; it
does no matching of its own. A row is used only if the page's amount and its fund list both agree
with the data. Anything else is printed at build and the page shows it as not traced.

registry/reserve-funds.csv covers what a page says in a sentence rather than a table. Each entry
quotes that sentence, and is dropped if the quote is no longer on upstream's page.
"""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from . import config

LINE = "Contributions from reserves"
CORPORATE = "Corporate Accounts"  # the City's own service label for its city-wide accounts
_ROW = re.compile(r"^\|\s*(\d+)[^|]*\|\s*([\d.,]+)\s*\|\s*([^|]+?)\s*\|")
_FUND = re.compile(r"^(.+?)\s+([\d.,]+)$")


def _num(s: str) -> float:
    return float(s.replace(",", ""))


def _tables(text: str):
    """(source_row, $ millions, [(fund, $ millions)]) for each line of the 'What it holds' tables."""
    on = False
    for line in text.splitlines():
        if not line.startswith("|"):
            on = False
        elif "What it holds" in line:
            on = True
        elif on and (m := _ROW.match(line)):
            parts = [_FUND.match(p.strip()) for p in m[3].split(";")]
            yield int(m[1]), _num(m[2]), [(p[1], _num(p[2])) for p in parts] if all(parts) else []


def traced(repo: Path, nrows: pd.DataFrame, years: list[int]) -> pd.DataFrame:
    """One line per year, program and fund, in dollars, shown positive."""
    r = nrows[(nrows["adj_category"] == LINE) & (nrows["service"].str.strip() == CORPORATE)]
    r = r.assign(source_row=pd.to_numeric(r["source_row"]))
    draws = (-r.groupby(["year", "source_row"])["value"].sum()).to_dict()
    program = r.groupby(["year", "source_row"])["program"].first().to_dict()
    extra = pd.read_csv(config.REGISTRY / "reserve-funds.csv", dtype=str)
    out = []
    for y in years:
        path = repo / "docs" / f"{y}-budget-restated.md"
        text = path.read_text(encoding="utf-8") if path.exists() else ""
        found = [(row, total, funds, "table") for row, total, funds in _tables(text)]
        for (row, total, quote), g in extra[extra["year"] == str(y)].groupby(["source_row", "row_millions", "quote"]):
            if quote in text:
                found.append((int(row), _num(total), [(x.fund, _num(x.millions)) for x in g.itertuples()], "text"))
            else:
                print(f"funds: {y} row {row}: the quote in reserve-funds.csv isn't on upstream's page any more; left out.")
        for row, total, funds, how in found:
            have = draws.get((y, row))
            # Upstream rounds each amount to $0.1M, so allow half of that per amount.
            if (have is None or not funds or abs(have / 1e6 - total) > 0.06
                    or abs(sum(v for _, v in funds) - total) > 0.05 * (len(funds) + 1) + 0.001):
                print(f"funds: {y} row {row}: upstream's page and the data don't agree; shown as not traced.")
                continue
            for fund, v in funds:
                out.append({"year": y, "program": program[(y, row)], "source_row": row,
                            "fund": fund[0].upper() + fund[1:], "value": v * 1e6, "row_value": have, "how": how})
    return pd.DataFrame(out, columns=["year", "program", "source_row", "fund", "value", "row_value", "how"])
