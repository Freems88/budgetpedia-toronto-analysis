"""Staff positions by program, from upstream's data/summaries/{year}.staff-positions.csv.

Counts only: upstream plans its own measures of cost per position. Its rule is to add up only the
`total` and `book only` rows; `change` and `repeat` rows are left out here too.

A row is tied to its program by upstream's approved table, mappings/staff-positions.program-codes.csv;
nothing is matched here. Where upstream gives one figure several program codes (the TTC's two), the row
carries all of them. A row with no approved code, or whose program isn't in that year's budget file,
keeps an empty `programs`, is printed, and still counts in the City's total.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from . import crosswalk

COUNTED = ("total", "book only")
COLUMNS = {"program", "kind", "total_positions", "operating_positions", "capital_positions", "basis"}


class PositionsError(RuntimeError):
    pass


def _same(s: str) -> str:
    return s.replace("\u2019", "'").strip()


def _num(s: str) -> float | None:
    return round(float(s), 2) if s.strip() else None


def build(repo: Path, nrows: pd.DataFrame, years: list[int]) -> list[dict]:
    codes = {(int(r.year), r.staff_program.strip()): r.code.split("+")
             for r in crosswalk._approved(repo, "staff-positions.program-codes.csv").itertuples()}
    rows = []
    for y in years:
        path = repo / "data" / "summaries" / f"{y}.staff-positions.csv"
        if not path.exists():
            print(f"positions: upstream has no staff positions for {y}.")
            continue
        df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")
        if COLUMNS - set(df.columns):
            raise PositionsError(f"positions: {path.name} has no column {sorted(COLUMNS - set(df.columns))}.")
        part = nrows[nrows["year"] == y]
        budget = dict(zip(part["program_code"], part["program_canonical"]))
        taken: dict[str, str] = {}
        for r in df[df["kind"].isin(COUNTED)].itertuples():
            code = codes.get((y, r.program.strip()), [])
            names = [budget[c] for c in code] if all(c in budget for c in code) else []
            if not names:
                print(f"positions: {y} '{r.program}' has no approved program code upstream, or no budget that year; "
                      "it counts only in the City's total.")
            for n in names:
                if n in taken:
                    raise PositionsError(f"positions: {y} '{r.program}' and '{taken[n]}' both match '{n}'.")
                taken[n] = r.program
            rows.append({"year": y, "name": _same(r.program), "programs": names, "positions": _num(r.total_positions),
                         "operating": _num(r.operating_positions), "capital": _num(r.capital_positions), "basis": r.basis})
    return rows
