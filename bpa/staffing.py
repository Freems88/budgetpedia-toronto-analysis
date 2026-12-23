"""Pay per operating position, by program and year, from upstream's output/staffing.csv.

The measure, its counts and its estimates are upstream's; nothing is worked out here beyond inflation and the
City-wide figure, which follows upstream's rule: add up pay and positions first, then divide, over the rows it
marks in_group_totals. A year whose rows no longer agree with the budget rows is left out and printed.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

COLUMNS = {"year", "code", "operating_positions", "count_source", "count_note", "pay", "capital_recoveries_off_pay",
           "support", "pay_per_position", "measure", "in_group_totals", "measure_note"}


class StaffingError(RuntimeError):
    pass


def _num(s: str) -> float | None:
    return float(s) if s.strip() else None


def _agrees(t: pd.DataFrame, direct: pd.Series, year: int) -> bool:
    """Pay and support make up the program's direct service costs. Money recovered from capital that isn't for staff
    is left out of both, so a program with recoveries can only come to more."""
    for r in t.itertuples():
        gap = float(r.pay) + float(r.support) - direct.get((year, r.code), 0.0)
        if gap < -1 or (gap > 1 and not float(r.capital_recoveries_off_pay)):
            print(f"staffing: {year} {r.program} doesn't agree with the budget rows (by {gap:,.2f}); the page leaves out {year}.")
            return False
    return True


def build(repo: Path, nrows: pd.DataFrame, years: list[int], factors: pd.DataFrame, base: int) -> list[dict]:
    df = pd.read_csv(repo / "output" / "staffing.csv", dtype=str, keep_default_na=False, encoding="utf-8")
    if COLUMNS - set(df.columns):
        raise StaffingError(f"staffing.csv: no column {sorted(COLUMNS - set(df.columns))}.")
    direct = nrows[nrows["group"] == "Direct service costs"].groupby(["year", "program_code"])["value"].sum()
    name = nrows.drop_duplicates("program_code").set_index("program_code")["program_canonical"]
    out = []
    for y in years:
        t = df[df["year"] == str(y)]
        if t.empty:
            print(f"staffing: upstream has no staffing measures for {y}.")
            continue
        if set(t["code"]) - set(name.index):
            raise StaffingError(f"staffing.csv: {y} has program codes the budget doesn't: {sorted(set(t['code']) - set(name.index))}.")
        if not _agrees(t, direct, y):
            continue
        up = factors.loc[base, "cpi"] / factors.loc[y, "cpi"]
        for r in t.itertuples():
            each = _num(r.pay_per_position) if r.measure == "yes" else None
            out.append({"year": y, "program": name[r.code], "positions": _num(r.operating_positions), "source": r.count_source,
                        "note": r.count_note if r.count_source != "city" else "", "measure_note": r.measure_note,
                        "pay": round(float(r.pay)), "nominal": each and round(each), "real": each and round(each * up),
                        "all_programs": r.in_group_totals == "yes", "estimated_real": bool(factors.loc[y, "est"])})
    return out
