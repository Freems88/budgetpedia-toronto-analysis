"""Staff positions by program, from upstream's data/summaries/{year}.staff-positions.csv.

Counts only: upstream plans its own measures of cost per position. Its rule is to add up only the
`total` and `book only` rows; `change` and `repeat` rows are left out here too.

A row is tied to a program in that year's budget file only when the name is the same, either the name
Council's decision uses or the budget-book name upstream paired it with (`book_program`). Curly and
straight apostrophes count as the same; nothing else is matched. Where upstream pairs one figure with
several budget programs (the TTC's two), the row carries all of them. Rows with no such name keep an
empty `programs` and still count in the City's total.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

COUNTED = ("total", "book only")
COLUMNS = {"program", "kind", "total_positions", "operating_positions", "capital_positions", "basis", "book_program"}


class PositionsError(RuntimeError):
    pass


def _same(s: str) -> str:
    return s.replace("\u2019", "'").strip()


def _num(s: str) -> float | None:
    return round(float(s), 2) if s.strip() else None


def build(repo: Path, nrows: pd.DataFrame, years: list[int]) -> list[dict]:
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
        budget = {_same(p): c for p, c in zip(part["program"], part["program_canonical"])}
        taken: dict[str, str] = {}
        for r in df[df["kind"].isin(COUNTED)].itertuples():
            book = [_same(x) for x in r.book_program.split(" + ")]
            if _same(r.program) in budget:
                names = [budget[_same(r.program)]]
            elif all(b in budget for b in book):
                names = [budget[b] for b in book]
            else:
                names = []
            for n in names:
                if n in taken:
                    raise PositionsError(f"positions: {y} '{r.program}' and '{taken[n]}' both match '{n}'.")
                taken[n] = r.program
            rows.append({"year": y, "name": _same(r.program), "programs": names, "positions": _num(r.total_positions),
                         "operating": _num(r.operating_positions), "capital": _num(r.capital_positions), "basis": r.basis})
    return rows
