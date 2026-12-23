"""Data files for the public page: settled years and settled lines only.

- Years: those with a published spreadsheet upstream (readiness level 'published').
- Statement lines: all of them, each with its caveat ids. Lines touched by a pending
  decision are shown with a note; whole years held back by one are left out.
- Programs across years: matched by upstream's program codes; only those in every page year.
  The latest year on its own lists every program (latest.json).

Each file is JSON {rows, meta}: meta names the upstream commit and carries this module's
own text, so a reader can see how every number was made.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from . import caveats, config, crosswalk, functions, funds, groups, labels, load, parking, positions, readiness, review, staffing
from .analyses import statement_trends

# How each statement line is shown. Sign: positive = money in the direction the label says.
DISPLAY = {
    ("Internal transfers", "Contributions from reserves"): ("Drawn from reserves", -1),
    ("Internal transfers", "Contributions to reserves"): ("Put into reserves", 1),
    ("Internal transfers", "To capital"): ("Paid to capital", 1),
    ("Internal transfers", "Debt principal"): ("Debt principal repaid", 1),
}


def _num(x, nd=0):
    return None if pd.isna(x) else round(float(x), nd)


def _meta(manifest: dict, sources: str) -> list[dict]:
    return [
        {"label": "Upstream", "value": "github.com/HenrikBechmann/budgetpedia-toronto"},
        {"label": "Upstream commit", "value": manifest["upstream_commit"]},
        {"label": "Built on", "value": manifest["run_on"]},
        {"label": "Upstream files", "value": sources},
        {"label": "page.py", "value": Path(__file__).read_text(encoding="utf-8"), "type": "code", "lang": "python"},
    ]


class WalkError(RuntimeError):
    pass


def _walk(repo: Path, years: list[int], st: pd.DataFrame, manifest: dict) -> dict:
    """From the City's published totals to the restated statement, using upstream's reconciliation steps.

    Each step's revenue and expense effects come straight from output/{year}.reconciliation.csv.
    registry/reconciliation-steps.csv only gives step ids a plain label so that steps with one purpose
    show as one bar; upstream's own reason for every step travels with it. Revenues are shown positive.
    """
    labels = pd.read_csv(config.REGISTRY / "reconciliation-steps.csv", dtype=str).set_index("step")["label"]
    rec = load.reconciliations(repo, years)
    for c in ("revenue", "expense", "transfer"):
        rec[c] = pd.to_numeric(rec[c])
    out = []
    for y, g in rec.groupby("year"):
        pub = g[g["step"] == "As published"].iloc[0]
        adj = g[g["step"] == "Adjusted"].iloc[0]
        steps = g[~g["step"].isin(["As published", "Adjusted"])].copy()
        steps["base"] = steps["step"].str.split(".").str[0]
        unknown = sorted(set(steps["base"]) - set(labels.index))
        if unknown:
            print(f"walk: {y} has steps with no label in reconciliation-steps.csv: {unknown}; shown as 'Other'.")
        steps["label"] = steps["base"].map(labels).fillna("Other")
        stmt = st[(st["year"] == y) & (st["level"] == "item")].set_index("item")["value"]
        for measure, col, sign in (("revenue", "revenue", -1), ("expense", "expense", 1)):
            start, end = sign * pub[col], sign * adj[col]
            if abs(start + sign * steps[col].sum() - end) > config.CENTS_TOLERANCE * len(steps):
                raise WalkError(f"{y} {measure}: published total plus steps doesn't equal the adjusted total.")
            line = "Revenues" if measure == "revenue" else "Expenses"
            if abs(end - stmt[line]) > config.CENTS_TOLERANCE:
                raise WalkError(f"{y} {measure}: the adjusted total isn't the statement's {line} line.")
            out.append({"year": int(y), "measure": measure, "kind": "start", "label": "As the City published it",
                        "amount": _num(start), "steps": "", "reasons": []})
            for label, sg in steps.groupby("label"):
                amt = sign * sg[col].sum()
                if abs(amt) < 0.5:
                    continue
                hit = sg[sg[col].abs() >= 0.5]
                out.append({"year": int(y), "measure": measure, "kind": "step", "label": label, "amount": _num(amt),
                            "steps": ";".join(dict.fromkeys(hit["base"])),
                            "reasons": [{"step": r.step, "rows": int(r.rows), "amount": _num(sign * getattr(r, col)),
                                         "reason": r.reason} for r in hit.itertuples()]})
            out.append({"year": int(y), "measure": measure, "kind": "end", "label": "Restated",
                        "amount": _num(end), "steps": "", "reasons": []})
    return {
        "rows": out,
        "meta": _meta(manifest, "output/{year}.reconciliation.csv; output/{year}.statement.csv")
                + [{"label": "Labels", "value": (config.REGISTRY / "reconciliation-steps.csv").read_text(encoding="utf-8"), "type": "code"},
                   {"label": "Sign", "value": "Revenues positive. A step's amount is its effect on the line: negative lowers it."}],
    }



UNMATCHED = "Programs not in every year"


def _growth(nrows: pd.DataFrame, matched: set, years: list[int], st: pd.DataFrame,
            cpi: pd.Series, base: int, manifest: dict) -> dict:
    """Each statement group line, split by program, so a change between two years can be put down
    to the programs that made it. Programs that aren't in every year are summed into one
    row per year, so the parts always add up to the statement line. Internal charges are left out,
    as everywhere else on the page."""
    r = nrows[nrows["adj_type"].isin(["expense", "revenue"]) & (nrows["group"] != "Internal charges")].copy()
    r["item"] = r["adj_type"].map({"expense": "Expenses", "revenue": "Revenues"})
    r["who"] = r["program_canonical"].where(r["program_canonical"].isin(matched), UNMATCHED)
    g = r.groupby(["item", "group", "who", "year"])["value"].sum().reset_index()
    # Contract: the parts of each line add up to the statement's line, every year.
    stg = st[st["level"] == "group"].set_index(["year", "item", "group"])["value"]
    tot = g.groupby(["year", "item", "group"])["value"].sum()
    bad = [(k, v, stg.get(k)) for k, v in tot.items() if stg.get(k) is None or abs(v - stg[k]) > config.CENTS_TOLERANCE * 10]
    if bad:
        raise WalkError(f"growth: program parts don't add up to the statement line: {bad[:3]}")
    rows = []
    for x in g.itertuples():
        if round(x.value) == 0:
            continue
        c = cpi.get(x.year, cpi.iloc[-1])
        rows.append({"line_id": f"Operating|{x.item}|{x.group}", "program": x.who, "matched": x.who != UNMATCHED,
                     "year": int(x.year), "nominal": _num(x.value), "real": _num(x.value * cpi[base] / c)})
    return {
        "rows": rows,
        "meta": _meta(manifest, "output/{year}.normalized-budget.csv; output/{year}.statement.csv")
                + [{"label": "Lines", "value": "Statement group lines under Revenues and Expenses, except Internal charges."},
                   {"label": "Programs", "value": f"Programs in every year, matched by upstream's program codes, one row each; all others summed as '{UNMATCHED}'. The parts add up to the statement line (checked at build)."}],
    }


RESERVE_LINES = {"Contributions from reserves": ("from", -1), "Contributions to reserves": ("into", 1)}


def _reserves(repo: Path, years: list[int], nrows: pd.DataFrame, st: pd.DataFrame, base: int, manifest: dict) -> dict:
    """Reserve draws and contributions by program, each year with the program names that year uses.

    `corporate` marks the City's city-wide accounts: rows whose service is "Corporate Accounts" in the
    City's file. No names are matched across years. Both directions are shown positive. The parts add
    up to the two statement lines (checked here).

    Upstream's rows don't name the reserve fund. Where its yearly pages trace a corporate draw to
    funds, those come as rows with kind "fund" (see funds.py), and what is left of that account's
    draw as "Not traced to a fund". Kind "program" rows are the full amounts; don't add the two.
    """
    r = nrows[nrows["adj_category"].isin(RESERVE_LINES)].copy()
    r["direction"] = r["adj_category"].map(lambda c: RESERVE_LINES[c][0])
    r["v"] = r["value"] * r["adj_category"].map(lambda c: RESERVE_LINES[c][1])
    r["corporate"] = r["service"].str.strip() == funds.CORPORATE
    g = r.groupby(["year", "direction", "corporate", "program"])["v"].sum().reset_index()
    items = st[(st["section"] == "Internal transfers") & (st["level"] == "item")].set_index(["year", "item"])
    for (y, d), part in g.groupby(["year", "direction"]):
        item = next(k for k, (dd, _) in RESERVE_LINES.items() if dd == d)
        want = items.loc[(y, item), "value"] * RESERVE_LINES[item][1]
        if abs(part["v"].sum() - want) > config.CENTS_TOLERANCE * 10:
            raise WalkError(f"reserves: {y} {item} by program is {part['v'].sum():,.2f}, the statement says {want:,.2f}.")
    f = st.groupby("year").agg(cpi=("cpi", "first"), pop=("population", "first"),
                               est=("cpi_basis", lambda s: s.str.startswith("ESTIMATE").any()))
    f["est"] = f["est"] | st.groupby("year")["population_basis"].agg(lambda s: s.str.startswith("ESTIMATE").any())
    cb = f.loc[base, "cpi"]
    rows = []

    def add(kind, x, v, fund=""):
        if round(v) == 0:
            return
        real = v * cb / f.loc[x.year, "cpi"]
        rows.append({"kind": kind, "year": int(x.year), "direction": x.direction, "corporate": bool(x.corporate),
                     "program": x.program, "fund": fund,
                     "nominal": _num(v), "real": _num(real), "real_per_resident": _num(real / f.loc[x.year, "pop"], 2),
                     "estimated_real": bool(f.loc[x.year, "est"])})

    tr = funds.traced(repo, nrows, years)
    for x in g.sort_values(["year", "direction", "v"], ascending=[True, True, False]).itertuples():
        add("program", x, x.v)
        t = tr[(tr["year"] == x.year) & (tr["program"] == x.program)]
        if x.direction != "from" or not x.corporate or t.empty:
            continue
        for fund, v in t.groupby("fund")["value"].sum().sort_values(ascending=False).items():
            add("fund", x, v, fund)
        left = x.v - t.drop_duplicates("source_row")["row_value"].sum()
        if left > 5e4:  # less than upstream's rounding is nothing
            add("fund", x, left, "Not traced to a fund")
    return {
        "rows": rows,
        "meta": _meta(manifest, "output/{year}.normalized-budget.csv; output/{year}.statement.csv; docs/{year}-budget-restated.md")
                + [{"label": "Rows", "value": "adj_category 'Contributions from reserves' (direction 'from') and 'Contributions to reserves' (direction 'into'), summed by program. Both shown positive."},
                   {"label": "Programs", "value": "As named in each year's file; not matched across years. The parts add up to the statement lines (checked at build)."},
                   {"label": "City-wide accounts", "value": "corporate = the City's service column says 'Corporate Accounts'."},
                   {"label": "Funds", "value": "kind 'fund': read from the 'What it holds' tables in upstream's docs/{year}-budget-restated.md, and registry/reserve-funds.csv. Upstream's matching, rounded to $0.1M; its data rows don't name a fund. Don't add kind 'fund' to kind 'program'."},
                   {"label": "funds.py", "value": Path(funds.__file__).read_text(encoding="utf-8"), "type": "code", "lang": "python"}],
    }


REST = "Everything else"


def _part_context(r: pd.DataFrame, year: int) -> dict:
    """What other public documents say about a part, from registry/part-context.csv, by (group, label).

    Each row is for one year and one program's amount in the part. It is left out, and the build says so,
    when the page moves to another year or the amount no longer matches the data.
    """
    out = {}
    for x in pd.read_csv(config.REGISTRY / "part-context.csv", dtype=str, keep_default_na=False, encoding="utf-8").itertuples():
        hit = (r["item"] == "Expenses") & (r["group"] == x.group) & (r["part"] == x.label) & (r["program_canonical"] == x.program)
        got = r.loc[hit, "value"].sum() / 1e6
        if int(x.year) != year or abs(got - float(x.amount_millions)) > 0.051:
            print(f"part-context.csv: left out the {x.year} note on '{x.label}': {x.program} is {got:,.1f}M in {year}, the note says {x.amount_millions}M.")
            continue
        links = [dict(zip(("label", "url"), q.split("|", 1))) for q in x.sources.split(";") if q]
        out[(x.group, x.label)] = {"program": x.program, "text": x.text, "sources": links}
    return out


def _latest(nrows: pd.DataFrame, year: int, st: pd.DataFrame, base: int, manifest: dict) -> dict:
    """The latest year only, every program: each Revenues and Expenses line by program, and for the
    expense lines also by what the money buys. One year needs no name matching, so nothing is left out.

    `part` is a plain label from registry/expense-parts.csv for the City's own labels (the first rule
    that matches a row wins); the rest of the line is 'Everything else'. Lines with no rules have an
    empty part. The parts of every line add up to the statement (checked here).
    """
    r = nrows[(nrows["year"] == year) & nrows["adj_type"].isin(["expense", "revenue"])
              & (nrows["group"] != "Internal charges")].copy()
    r["item"] = r["adj_type"].map({"expense": "Expenses", "revenue": "Revenues"})
    r["corporate"] = r["service"].str.strip() == funds.CORPORATE
    rules = pd.read_csv(config.REGISTRY / "expense-parts.csv", dtype=str, keep_default_na=False, encoding="utf-8")
    r["part"] = ""
    r.loc[(r["item"] == "Expenses") & r["group"].isin(rules["group"]), "part"] = REST
    for x in rules.itertuples():
        hit = (r["item"] == "Expenses") & (r["group"] == x.group) & (r["part"] == REST) & (r[x.column].str.strip() == x.match)
        if not hit.any():
            print(f"expense-parts.csv: no {year} rows in {x.group} have {x.column} '{x.match}'.")
        r.loc[hit, "part"] = x.label
    notes = {(x.group, x.label): x.note for x in rules.itertuples() if x.note}
    context = _part_context(r, year)

    s = st[st["year"] == year]
    want = s[s["level"] == "group"].set_index(["item", "group"])["value"]
    got = r.groupby(["item", "group"])["value"].sum()
    for k in want.index:
        if k[0] in ("Expenses", "Revenues") and k[1] != "Internal charges" \
                and abs(got.get(k, 0) - want[k]) > config.CENTS_TOLERANCE * 10:
            raise WalkError(f"latest: {year} {k} by program is {got.get(k, 0):,.2f}, the statement says {want[k]:,.2f}.")
    cpi, pop = s["cpi"].iloc[0], s["population"].iloc[0]
    cb = st.loc[st["year"] == base, "cpi"].iloc[0]
    est = bool(s["cpi_basis"].str.startswith("ESTIMATE").any() or s["population_basis"].str.startswith("ESTIMATE").any())
    g = r.groupby(["item", "group", "part", "program_canonical", "corporate"])["value"].sum().reset_index()
    rows = []
    for x in g.itertuples():
        real = x.value * cb / cpi
        rows.append({"year": year, "item": x.item, "group": x.group, "part": x.part, "program": x.program_canonical,
                     "corporate": bool(x.corporate), "nominal": _num(x.value), "real": _num(real),
                     "real_per_resident": _num(real / pop, 4), "estimated_real": est,
                     "note": notes.get((x.group, x.part), ""), "context": context.get((x.group, x.part))})
    return {
        "rows": rows,
        "meta": _meta(manifest, "output/{year}.normalized-budget.csv; output/{year}.statement.csv")
                + [{"label": "Year", "value": f"{year} only. All programs, with upstream's display names."},
                   {"label": "Lines", "value": "Statement group lines under Revenues and Expenses, except Internal charges. The parts add up to each statement line (checked at build)."},
                   {"label": "Parts", "value": "Plain labels for the City's category, sub-category and commitment item, from registry/expense-parts.csv. Upstream's groups are unchanged."},
                   {"label": "context", "value": "What other public documents say about a part, with links, from registry/part-context.csv. Not Budgetpedia's."},
                   {"label": "City-wide accounts", "value": "corporate = the City's service column says 'Corporate Accounts'."}],
    }


def _other_revenue(nrows: pd.DataFrame, st: pd.DataFrame, base: int, manifest: dict) -> dict:
    """What "All other revenue" is made of, every year.

    Each of upstream's grouping rules (group_rule_id) has a plain label in registry/other-revenue-parts.csv;
    what no rule there covers is 'Everything else'. A rule only counts when its rows also have the City
    sub-category written beside it, so renumbered rules can't put money under the wrong label.
    The parts add up to the statement line every year (checked here).
    """
    line = "All other revenue"
    r = nrows[(nrows["adj_type"] == "revenue") & (nrows["group"] == line)].copy()
    rules = pd.read_csv(config.REGISTRY / "other-revenue-parts.csv", dtype=str, keep_default_na=False, encoding="utf-8")
    r["part"] = REST
    for x in rules[rules["rule"] != ""].itertuples():
        hit = (r["group_rule_id"] == x.rule) & (r["sub_category"].str.strip() == x.sub_category)
        gone = sorted(set(r["year"]) - set(r.loc[hit, "year"]))
        if gone:
            print(f"other-revenue-parts.csv: rule {x.rule} ({x.sub_category}) matched no rows in {gone}.")
        r.loc[hit, "part"] = x.label
    notes = {x.label: x.note for x in rules.itertuples() if x.note}
    want = st[(st["item"] == "Revenues") & (st["group"] == line)].set_index("year")
    cb = want.loc[base, "cpi"]
    rows = []
    for y, g in r.groupby("year"):
        w = want.loc[y]
        if abs(g["value"].sum() - w["value"]) > config.CENTS_TOLERANCE * 10:
            raise WalkError(f"other revenue: {y} parts are {g['value'].sum():,.2f}, the statement says {w['value']:,.2f}.")
        est = w["cpi_basis"].startswith("ESTIMATE") or w["population_basis"].startswith("ESTIMATE")
        for part, v in g.groupby("part")["value"].sum().items():
            real = v * cb / w["cpi"]
            rows.append({"year": int(y), "part": part, "nominal": _num(v), "real": _num(real),
                         "real_per_resident": _num(real / w["population"], 2), "estimated_real": bool(est),
                         "note": notes.get(part, "")})
    return {
        "rows": rows,
        "meta": _meta(manifest, "output/{year}.normalized-budget.csv; output/{year}.statement.csv")
                + [{"label": "Parts", "value": "Plain labels for upstream's grouping rules, from registry/other-revenue-parts.csv. The parts add up to the statement line every year (checked at build)."}],
    }


def build(repo: Path, out: Path, manifest: dict) -> Path:
    years, _ = readiness.eligible_years(repo, "published")
    st = statement_trends.build(repo, years)
    base = int(st.attrs["real_base_year"])

    # Statement order: section, then item as upstream orders it, subtotal before its groups.
    sec_rank = {"Operating": 0, "Internal transfers": 1, "Balance": 2}
    item_rank = st.groupby("item")["order"].min().to_dict()
    item_rank.update({"Revenues": -3, "Expenses": -2, "Operating surplus": -1})
    keys = ["section", "item", "group"]
    rank = (st.assign(k=list(zip(st["section"].map(sec_rank), st["item"].map(item_rank),
                                 st["level"] == "group", st["order"])))
            .groupby(keys)["k"].min().sort_values())
    pos = {k: i + 1 for i, k in enumerate(rank.index)}

    rows = []
    for r in st.itertuples():
        label, sign = DISPLAY.get((r.section, r.item), (r.group or r.item, 1))
        est = r.cpi_basis.startswith("ESTIMATE") or r.population_basis.startswith("ESTIMATE")
        rows.append({
            "line_id": f"{r.section}|{r.item}|{r.group}",
            "position": pos[(r.section, r.item, r.group)],
            "section": r.section, "item": r.item, "group": r.group, "label": label,
            "level": r.level, "year": int(r.year),
            "nominal": _num(r.value * sign), "real": _num(r.real * sign),
            "real_per_resident": _num(r.real_per_capita * sign, 2),
            "rows": int(r.rows), "estimated_real": bool(est), "caveats": r.caveats,
        })
    def statement_doc():
        return {
        "rows": sorted(rows, key=lambda d: (d["position"], d["year"])),
        "meta": _meta(manifest, "output/{year}.statement.csv; data/summaries/toronto.price-index.csv; "
                                "data/summaries/toronto.population.csv")
                + [{"label": "Constant dollars", "value": f"{base} dollars, Toronto CPI (Statistics Canada 18-10-0005-01)"},
                   {"label": "Sign", "value": "Revenues and the operating surplus are positive; reserve draws are shown as positive 'Drawn from reserves'."}],
    }

    nrows = crosswalk.apply(load.rows(repo, years), repo)  # upstream's approved program codes
    nrows = crosswalk.services(nrows, repo)  # and its approved service codes
    exp = nrows[(nrows["adj_type"] == "expense") & (nrows["group"] != "Internal charges")]
    by_prog = exp.groupby(["program_canonical", "year"])["value"].sum().unstack().dropna()
    cpi = load.price_index(repo).set_index("year")["cpi"]
    first, last = years[0], years[-1]
    prog_rows = []
    for p, v in by_prog.iterrows():
        row = {"program": p}
        for y in years:
            row[f"nominal_{y}"] = _num(v[y])
            c = cpi.get(y, cpi.iloc[-1])
            row[f"real_{y}"] = _num(v[y] * cpi[base] / c)
        prog_rows.append(row)
    prog_rows.sort(key=lambda d: -d[f"nominal_{last}"])
    programs = {
        "rows": prog_rows,
        "meta": _meta(manifest, "output/{year}.normalized-budget.csv")
                + [{"label": "Measure", "value": "Expenses (adj_type = expense), excluding the Internal charges group, by program."},
                   {"label": "Programs", "value": f"{len(prog_rows)} of {nrows['program_canonical'].nunique()} programs: those in every year {first} to {last}, "
                                                  f"matched by upstream's mappings/codes.programs.csv."}],
    }

    # A caveat that a pending decision covers is shown once, as the pending item.
    cav = caveats.table()
    swap = {r.caveat_id: r.pending for r in cav.itertuples() if r.pending}
    for r in rows:
        r["caveats"] = ";".join(dict.fromkeys(swap.get(c, c) for c in r["caveats"].split(";") if c))

    # Program detail: the same rows as the table, broken down by upstream's own groups and the
    # City's service names. Sums only; no row is re-sorted. Internal charges stay out, as in the table.
    # Programs in the comparison table have every year; the others have the latest year only.
    shown = set(by_prog.index)
    pr = nrows[nrows["program_canonical"].isin(shown) | (nrows["year"] == last)]
    parts = []
    e = pr[(pr["adj_type"] == "expense") & (pr["group"] != "Internal charges")]
    parts.append(e.groupby(["program_canonical", "year", "group"])["value"].sum().reset_index()
                 .assign(kind="expense", item="Expenses").rename(columns={"group": "label"}))
    rv = pr[pr["adj_type"] == "revenue"]
    parts.append(rv.groupby(["program_canonical", "year", "group"])["value"].sum().reset_index()
                 .assign(kind="revenue", item="Revenues").rename(columns={"group": "label"}))
    parts.append(e.groupby(["program_canonical", "year", "service_name"])["value"].sum().reset_index()
                 .assign(kind="service", item="Expenses").rename(columns={"service_name": "label"}))
    # What the City called the service that year, where that isn't the name shown.
    called = {k: " / ".join(sorted({s for s in g if s != k[2]}))
              for k, g in e[e["value"] != 0].assign(service=e["service"].str.strip())
              .groupby(["program_canonical", "year", "service_name"])["service"]}
    res = pr[pr["adj_category"].isin(RESERVE_LINES)]
    parts.append(res.assign(value=res["value"] * res["adj_category"].map(lambda c: RESERVE_LINES[c][1]))
                 .groupby(["program_canonical", "year", "adj_category"])["value"].sum().reset_index()
                 .assign(kind="reserve").rename(columns={"adj_category": "item"})
                 .assign(label=lambda d: d["item"].map(lambda i: DISPLAY[("Internal transfers", i)][0])))
    det = pd.concat(parts, ignore_index=True)
    det = det[det["value"].round(0) != 0]
    det["group"] = det["label"].where(det["kind"].isin(["expense", "revenue"]), "")
    det = caveats.attach(det, item_col="item", group_col="group", program_col="program_canonical")
    # Only caveats that name a program travel to its detail. One that names a statement line but no
    # program is about some rows of that line, which may be in any program; the notes section has it.
    named = set(cav.loc[cav["match_program"] != "", "caveat_id"])
    det["caveats"] = det["caveats"].map(lambda s: ";".join(x for x in s.split(";") if x in named))
    svc_code = {(r.program_canonical, r.service_name): r.service_code
                for r in e[["program_canonical", "service_name", "service_code"]].drop_duplicates().itertuples()}
    detail_rows = []
    for r in det.sort_values(["program_canonical", "kind", "label", "year"]).itertuples():
        c = cpi.get(r.year, cpi.iloc[-1])
        detail_rows.append({
            "program": r.program_canonical, "kind": r.kind, "label": r.label, "year": int(r.year),
            "nominal": _num(r.value), "real": _num(r.value * cpi[base] / c),
            "listed_as": called.get((r.program_canonical, r.year, r.label), "") if r.kind == "service" else "",
            "caveats": ";".join(dict.fromkeys(swap.get(x, x) for x in r.caveats.split(";") if x)),
            "service_notes": ";".join(caveats.for_service(svc_code.get((r.program_canonical, r.label), ""), int(r.year))) if r.kind == "service" else "",
        })
    detail = {
        "rows": detail_rows,
        "meta": _meta(manifest, "output/{year}.normalized-budget.csv")
                + [{"label": "Expenses", "value": "adj_type = expense, by upstream's group column, excluding Internal charges (same total as the program table)."},
                   {"label": "Revenues", "value": "adj_type = revenue, by upstream's group column: the program's own revenues. Property tax and other general revenue are not assigned to programs."},
                   {"label": "Services", "value": "The same expenses by the City's service column, matched across years by upstream's mappings/codes.services.csv and shown under the latest name. listed_as is the City's name that year where it differs."},
                   {"label": "Reserves", "value": "adj_category 'Contributions from reserves' and 'Contributions to reserves' booked in the program, both shown positive (kind = reserve)."},
                   {"label": "Years", "value": f"Every year for programs that are in all of them; {last} only for the others."},
                   {"label": "Left out", "value": "Other internal transfers (adj_type = transfer), such as debt principal and money to capital."}],
    }
    walk = _walk(repo, years, st, manifest)
    growth = _growth(nrows, set(by_prog.index), years, st, cpi, base, manifest)
    reserves = _reserves(repo, years, nrows, st, base, manifest)
    latest = _latest(nrows, last, st, base, manifest)
    other_revenue = _other_revenue(nrows, st, base, manifest)
    f = st.groupby("year").agg(cpi=("cpi", "first"), pop=("population", "first"),
                               est=("cpi_basis", lambda s: s.str.startswith("ESTIMATE").any()),
                               pest=("population_basis", lambda s: s.str.startswith("ESTIMATE").any()))
    f["est"] = f["est"] | f["pest"]
    tickets = {
        "rows": parking.build(repo, years, f, base),
        "meta": _meta(manifest, "docs/{year}-budget-restated.md (Parking tags as a whole)")
                + [{"label": "Basis", "value": "The City's own figures, as upstream's pages bring them together. Not sums of budget rows, so don't add them to or take them off any other line."},
                   {"label": "parking.py", "value": Path(parking.__file__).read_text(encoding="utf-8"), "type": "code", "lang": "python"}],
    }
    grows = groups.apply(nrows, repo)  # upstream's approved groupings of programs
    basis = [{"label": "Groupings", "value": "Upstream's mappings/program-organization.csv, filters.csv and program-filters.csv, approved rows only."},
             {"label": "groups.py", "value": Path(groups.__file__).read_text(encoding="utf-8"), "type": "code", "lang": "python"}]
    by_funding = {
        "rows": groups.surplus(grows, st, f, base),
        "meta": _meta(manifest, "output/{year}.normalized-budget.csv; output/{year}.statement.csv; mappings/program-filters.csv")
                + [{"label": "Surplus", "value": "Revenues less expenses and less charges between divisions. The charges are about zero city-wide but not for one group. The parts add up to the statement's operating surplus every year (checked at build)."}] + basis,
    }
    organization = {
        "rows": groups.organization(grows, last, f, base),
        "meta": _meta(manifest, "output/{year}.normalized-budget.csv; mappings/program-organization.csv")
                + [{"label": "Year", "value": f"{last} only. The City's areas change between years."},
                   {"label": "Amounts", "value": "expense leaves out charges between divisions (charges), as the program table does."}] + basis,
    }
    fn_years = functions.grouped_years(repo, years)
    by_function = {
        "rows": functions.build(repo, nrows, fn_years, st, f, base),
        "meta": _meta(manifest, "output/{year}.normalized-budget.csv; mappings/lens-groupings.csv; mappings/service-functions.*.csv; mappings/codes.services.csv")
                + [{"label": "Years", "value": f"{', '.join(map(str, fn_years))}: the years whose services upstream has grouped."},
                   {"label": "code", "value": "Upstream's service code. It stays the same when a service is renamed or moves to another program."},
                   {"label": "Amounts", "value": "Expenses without charges between divisions, by service. They add up to the statement in each year (checked at build)."},
                   {"label": "functions.py", "value": Path(functions.__file__).read_text(encoding="utf-8"), "type": "code", "lang": "python"}],
    }
    moves = {"rows": crosswalk.moves(repo, nrows),
             "meta": _meta(manifest, "mappings/program-scope-changes.csv; mappings/codes.programs.csv; output/{year}.normalized-budget.csv")
                     + [{"label": "nominal", "value": "The service's expenses in the program it moved to, in the year it moved. Looked up here; upstream lists only the move. partly = the program it left still budgets for the service. Moves under $50,000 are left out."}]}
    stray = {p for c in cav["match_program"] for p in c.split(";") if p} - set(nrows["program_canonical"])
    if stray:
        raise WalkError(f"caveats.csv: no program is named {sorted(stray)}. Use upstream's display names.")
    stray = {s for c in cav["match_service"] for s in c.split(";") if s} - set(nrows["service_code"])
    if stray:
        raise WalkError(f"caveats.csv: no service has the code {sorted(stray)}.")
    vague = {
        "rows": labels.build(nrows, last, f, base),
        "meta": _meta(manifest, "output/{year}.normalized-budget.csv")
                + [{"label": "Labels", "value": (config.REGISTRY / "vague-labels.csv").read_text(encoding="utf-8"), "type": "code"},
                   {"label": "Years", "value": f"'Other Expenses' for every year, because the City uses that label in all of them; the others for {last} only."},
                   {"label": "per_resident", "value": "As budgeted, divided by population. real_per_resident is after inflation."},
                   {"label": "labels.py", "value": Path(labels.__file__).read_text(encoding="utf-8"), "type": "code", "lang": "python"}],
    }
    # The same rows are a part of Outsourcing in latest.json, so the two have to agree.
    for lab in {x["label"] for x in vague["rows"] if x["key"] in (labels.EVERY_YEAR, "contracts-general")}:
        a = sum(x["nominal"] for x in vague["rows"] if x["label"] == lab and x["year"] == last)
        b = sum(x["nominal"] for x in latest["rows"] if x["part"] == lab)
        if abs(a - b) > 100:
            raise WalkError(f"labels: '{lab}' is {a:,} here and {b:,} in latest.json.")
    links = {"rows": load.year_links(repo, years), "meta": _meta(manifest, "README.md")}
    staff = {
        "rows": positions.build(repo, nrows, years),
        "meta": _meta(manifest, "data/summaries/{year}.staff-positions.csv; mappings/staff-positions.program-codes.csv")
                + [{"label": "Rows", "value": "kind 'total' and 'book only', as upstream says to add up. 'change' and 'repeat' rows are left out."},
                   {"label": "Basis", "value": "approved = Council's decision; recommended = staff's figure from before it (2023); book estimate = the budget book's total, where the decision gives none."},
                   {"label": "Split", "value": "operating and capital are empty where the City doesn't state them."},
                   {"label": "Programs", "value": "Matched by upstream's mappings/staff-positions.program-codes.csv, approved rows only."},
                   {"label": "positions.py", "value": Path(positions.__file__).read_text(encoding="utf-8"), "type": "code", "lang": "python"}],
    }

    pay = {
        "rows": staffing.build(repo, nrows, years, f, base),
        "meta": _meta(manifest, "output/staffing.csv")
                + [{"label": "Pay", "value": "Upstream's measure: salaries and benefits, less what capital projects pay back for staff, divided by operating positions."},
                   {"label": "source", "value": "city = the City's own count; estimate = upstream's estimate, with its reason in note; none = no usable count."},
                   {"label": "all_programs", "value": "true = one of the programs upstream adds up for the City as a whole."},
                   {"label": "staffing.py", "value": Path(staffing.__file__).read_text(encoding="utf-8"), "type": "code", "lang": "python"}],
    }

    page_years = set(years)
    svc_name = nrows.sort_values("year").groupby("service_code")["service_name"].last().to_dict()
    notes = []
    for c in cav.itertuples():
        if c.pending or (c.years and not page_years & caveats.years(c.years)):
            continue
        notes.append({"id": c.caveat_id, "kind": "caveat", "years": c.years,
                      "applies_to": " / ".join(filter(None, (", ".join(filter(None, m.split(";")))
                                                              for m in (c.match_item, c.match_group, c.match_program))))
                                    or ", ".join(dict.fromkeys(svc_name[s] for s in c.match_service.split(";") if s)) or "everything",
                      "text": c.caveat, "source": c.source})
    for p in review.pending().itertuples():
        if not p.public_text:
            continue  # bookkeeping only; not shown on the public page
        notes.append({"id": p.id, "kind": "held back" if p.page_treatment == "excluded" else "pending",
                      "years": p.years, "applies_to": p.blocks, "text": p.public_text, "source": p.source})
    notes_doc = {"rows": notes, "meta": _meta(manifest, "notes/known-data-problems.md; sessions/agenda.md")}

    d = out / "page"
    d.mkdir(parents=True, exist_ok=True)
    for name, doc in (("statement", statement_doc()), ("programs", programs), ("program_detail", detail), ("walk", walk), ("growth", growth), ("reserves", reserves), ("latest", latest), ("other_revenue", other_revenue), ("parking", tickets), ("links", links), ("moves", moves), ("positions", staff), ("staffing", pay), ("surplus_by_funding", by_funding), ("organization", organization), ("functions", by_function), ("labels", vague), ("notes", notes_doc)):
        (d / f"{name}.json").write_text(json.dumps(doc, indent=1, allow_nan=False), encoding="utf-8")
    return d
