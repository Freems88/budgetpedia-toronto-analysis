"""Read upstream files into tidy frames. Discovery is by file name, so new years
(2019 when it lands) and re-runs of normalize_year.py are picked up with no code change."""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from . import caveats, config


class SchemaError(RuntimeError):
    pass


def _check_columns(df: pd.DataFrame, expected: list[str], path: Path) -> None:
    missing = [c for c in expected if c not in df.columns]
    if missing:
        raise SchemaError(f"{path.name}: missing columns {missing}. Upstream schema changed?")


def years_with(repo: Path, pattern: str) -> list[int]:
    """Years for which upstream has a file like output/{year}.statement.csv."""
    rx = re.compile(r"^(\d{4})\." + re.escape(pattern) + r"$")
    found = []
    for p in (repo / "output").glob(f"*.{pattern}"):
        m = rx.match(p.name)
        if m:
            found.append(int(m.group(1)))
    return sorted(found)


def normalized_years(repo: Path) -> list[int]:
    return years_with(repo, "statement.csv")


def working_years(repo: Path) -> list[int]:
    return sorted(int(p.name[:4]) for p in (repo / "working").glob("*.operating-budget.csv"))


def _read(path: Path, expected: list[str]) -> pd.DataFrame:
    df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")
    _check_columns(df, expected, path)
    df["amount"] = pd.to_numeric(df["amount"], errors="raise")
    return df


def statements(repo: Path, years: list[int] | None = None) -> pd.DataFrame:
    years = years or normalized_years(repo)
    frames = []
    for y in years:
        df = _read(repo / "output" / f"{y}.statement.csv", config.STATEMENT_COLUMNS)
        df.insert(0, "year", y)
        df.insert(1, "line_no", range(1, len(df) + 1))  # upstream's own line order
        df["rows"] = pd.to_numeric(df["rows"])
        frames.append(df)
    out = pd.concat(frames, ignore_index=True)
    # A line is a group line if it has a group, otherwise it is a subtotal/item line.
    out["level"] = out["group"].map(lambda g: "group" if g else "item")
    out["value"] = out["amount"] * out["item"].map(
        lambda i: config.REVENUE_SIGN if i in ("Revenues", "Operating surplus") else 1
    )
    return out


def _display_labels(repo: Path, df: pd.DataFrame) -> pd.DataFrame:
    """Drop the stray "z" or "x" in front of a few of the City's labels, from upstream's approved
    lookup table. The source files keep the City's labels as published."""
    t = pd.read_csv(repo / "mappings" / "display-labels.csv", dtype=str, keep_default_na=False, encoding="utf-8")
    for x in t[t["status"].str.startswith("approved")].itertuples():
        hit = df["year"].isin(caveats.years(x.years)) & (df[x.column].str.strip() == x.published_label)
        if not hit.any():
            print(f"display-labels.csv: no {x.years} rows have {x.column} '{x.published_label}'.")
        df.loc[hit, x.column] = x.display_label
    return df


def rows(repo: Path, years: list[int] | None = None) -> pd.DataFrame:
    """Every normalized row, with provenance columns intact."""
    years = years or normalized_years(repo)
    frames = []
    for y in years:
        df = _read(repo / "output" / f"{y}.normalized-budget.csv", config.ROW_COLUMNS)
        frames.append(df)
    out = pd.concat(frames, ignore_index=True)
    out["year"] = out["year"].astype(int)
    out["program"] = out["program"].str.strip()
    out = _display_labels(repo, out)
    out["value"] = out["amount"].where(out["adj_type"] != "revenue", out["amount"] * config.REVENUE_SIGN)
    return out


def working(repo: Path, years: list[int] | None = None) -> pd.DataFrame:
    """The City's rows exactly as published (2019 included, which isn't normalized yet)."""
    years = years or working_years(repo)
    frames = [_read(repo / "working" / f"{y}.operating-budget.csv", config.WORKING_COLUMNS) for y in years]
    out = pd.concat(frames, ignore_index=True)
    out["year"] = out["year"].astype(int)
    return out


def reconciliations(repo: Path, years: list[int] | None = None) -> pd.DataFrame:
    years = years or normalized_years(repo)
    frames = []
    for y in years:
        df = pd.read_csv(repo / "output" / f"{y}.reconciliation.csv", dtype=str, keep_default_na=False)
        df.insert(0, "year", y)
        frames.append(df)
    return pd.concat(frames, ignore_index=True)


def price_index(repo: Path) -> pd.DataFrame:
    df = pd.read_csv(repo / "data" / "summaries" / "toronto.price-index.csv")
    return df[["year", "index_2002_100"]].rename(columns={"index_2002_100": "cpi"})


def population(repo: Path) -> pd.DataFrame:
    df = pd.read_csv(repo / "data" / "summaries" / "toronto.population.csv")
    return df[["year", "population"]]


def year_links(repo: Path, years: list[int]) -> list[dict]:
    """Upstream's explanation page and Google Sheet for each year. The sheets are listed in its README."""
    readme = (repo / "README.md").read_text(encoding="utf-8")
    sheets = {int(y): (int(rev), url) for y, rev, url in
              re.findall(r"^- (\d{4}), revision (\d+): \[Google Sheet\]\((https://docs\.google\.com/[^)\s]+)\)", readme, re.M)}
    out = []
    for y in sorted(years, reverse=True):
        if y not in sheets:
            print(f"links: no Google Sheet for {y} in upstream's README; only its page is linked.")
        rev, sheet = sheets.get(y, (None, ""))
        out.append({"year": y, "revision": rev, "sheet": sheet,
                    "page": f"https://github.com/HenrikBechmann/budgetpedia-toronto/blob/main/docs/{y}-budget-restated.md"})
    return out


def published_revisions(repo: Path) -> pd.DataFrame:
    p = repo / "data" / "products" / "revisions.csv"
    return pd.read_csv(p) if p.exists() else pd.DataFrame(columns=["year", "revision"])
