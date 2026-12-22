"""python -m bpa build [--repo PATH] [--min-status normalized|reviewed|published]
                     [--base-year YEAR] [--allow-proposed-crosswalk]

Re-run it whenever upstream changes. Each run writes out/ from scratch, with a
manifest naming the upstream commit and each year's produced_on date.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import date

import pandas as pd

from . import card, caveats, checks, config, crosswalk, load, page, readiness, review
from .analyses import program_trends, statement_trends


def build(args: argparse.Namespace) -> int:
    repo = config.upstream_repo(args.repo)
    out = config.OUT
    if out.exists():
        shutil.rmtree(out)
    (out / "checks").mkdir(parents=True)

    status = readiness.year_status(repo)
    status.to_csv(out / "readiness.csv", index=False)
    years, dropped = readiness.eligible_years(repo, args.min_status)
    years = [y for y in years if y in load.normalized_years(repo)]
    if not years:
        print(f"No years at status '{args.min_status}' or better.", file=sys.stderr)
        return 1

    # 1. Contract checks. Stop if upstream is inconsistent.
    stmt, rows = load.statements(repo, years), load.rows(repo, years)
    ok, results = checks.run_all(stmt, rows)
    for name, df in results.items():
        df.to_csv(out / "checks" / f"{name}.csv", index=False)
    for name, df in results.items():
        if not df["ok"].all():
            print(f"Check failed: {name}\n{df[~df['ok']].to_string(index=False)}", file=sys.stderr)
    if not ok and not args.ignore_checks:
        print("Contract checks failed; see out/checks/. Use --ignore-checks to continue anyway.", file=sys.stderr)
        return 2

    # 2. Crosswalk candidates for review (from all working years, 2019 included).
    proposed = crosswalk.propose(load.working(repo))
    proposed.to_csv(out / "program-crosswalk.proposed.csv", index=False)

    # 3. Analyses.
    st = statement_trends.build(repo, years, base_year=args.base_year)
    st.to_csv(out / "statement_panel.csv", index=False)
    base = st.attrs.get("real_base_year")
    statement_trends.wide(st, "real_per_capita").round(2).to_csv(out / "statement_real_per_capita.wide.csv")
    pt = program_trends.build(repo, years, proposed, allow_proposed=args.allow_proposed_crosswalk,
                              base_year=args.base_year)
    pt.to_csv(out / "program_panel.csv", index=False)

    # 4. Manifest and summary.
    manifest = {
        "run_on": date.today().isoformat(),
        "upstream_commit": config.upstream_commit(repo),
        "years": years,
        "dropped_years": dropped[["year", "level"]].to_dict("records"),
        "min_status": args.min_status,
        "real_dollars_base_year": base,
        "crosswalk": "approved + proposed (EXPLORATORY)" if args.allow_proposed_crosswalk else "approved only",
        "checks_passed": bool(ok),
        "produced_on": results["produced_on"][["year", "rows_produced_on"]].to_dict("records"),
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, default=str), encoding="utf-8")
    (out / "summary.md").write_text(summary(st, pt, proposed, status, manifest), encoding="utf-8")
    review.write(out, proposed)
    data_dir = page.build(repo, out, manifest)
    site = out / "site"
    shutil.copytree(config.ROOT / "site", site)
    shutil.copytree(data_dir, site / "data")
    card.draw(site / "data" / "statement.json", site / "assets" / "card.png")
    (site / "data" / "manifest.json").write_text(json.dumps(manifest, indent=2, default=str), encoding="utf-8")
    print(f"Wrote {out} for {years[0]}-{years[-1]} (upstream {manifest['upstream_commit']}). Checks passed: {ok}.")
    return 0


def _m(x: float) -> str:
    return "" if pd.isna(x) else f"{x / 1e6:,.1f}"


def summary(st, pt, proposed, status, manifest) -> str:
    years = manifest["years"]
    first, last = years[0], years[-1]
    base = manifest["real_dollars_base_year"]
    lines = [
        "# Budgetpedia Toronto analysis: first pass",
        "",
        f"Upstream commit `{manifest['upstream_commit']}`, run {manifest['run_on']}. Years {first} to {last}, "
        f"status '{manifest['min_status']}' or better. Constant dollars are {base} dollars (Toronto CPI).",
        "",
        "**Read first:**",
        "",
    ]
    lines += [f"- {r.caveat} ({r.caveat_id})" for r in caveats.global_caveats().itertuples()]
    est = st.loc[st["cpi_basis"].str.startswith("ESTIMATE") | st["population_basis"].str.startswith("ESTIMATE"), "year"].unique()
    if len(est):
        lines.append(f"- Price index and/or population for {', '.join(map(str, sorted(est)))} are estimates "
                     "(the last Statistics Canada value carried forward). Real and per-resident figures for those years will move.")
    lines += ["", "## Year readiness", "", "| Year | Level | Note |", "|---|---|---|"]
    lines += [f"| {r.year} | {r.level} | {r.note} |" for r in status.itertuples()]

    lines += ["", f"## Statement, {first} and {last}, $ millions", "",
              f"| Line | {first} nominal | {last} nominal | {first} in {base} $ | {last} in {base} $ | Real change % | Caveats |",
              "|---|---:|---:|---:|---:|---:|---|"]
    key = ["section", "item", "group"]
    a = st[st["year"] == first].set_index(key)
    b = st[st["year"] == last].set_index(key)
    for idx in b.sort_values("order").index:
        if idx[0] == "Balance":
            continue
        name = idx[2] or f"**{idx[1]}**"
        ra, rb = (a.loc[idx] if idx in a.index else None), b.loc[idx]
        chg = "" if ra is None or abs(ra["real"]) < 10e6 else f"{(rb['real'] / ra['real'] - 1) * 100:,.1f}"
        cav = ";".join(sorted(set(filter(None, ((ra["caveats"] if ra is not None else "") + ";" + rb["caveats"]).split(";")))))
        lines.append(f"| {name} | {_m(ra['value']) if ra is not None else ''} | {_m(rb['value'])} | "
                     f"{_m(ra['real']) if ra is not None else ''} | {_m(rb['real'])} | {chg} | {cav} |")
    lines += ["", "Revenues and the operating surplus are shown as positive. Lines missing from a year are blank, not zero.", ""]

    counts = proposed["kind"].value_counts().to_dict()
    cont = pt.loc[pt["continuous"], "program_canonical"].nunique()
    total = pt["program_canonical"].nunique()
    lines += ["## Programs", "",
              f"{cont} of {total} program names appear in every year from {first} to {last}. Only those can be followed "
              f"across years today (crosswalk: {manifest['crosswalk']}).", "",
              f"Crosswalk candidates in `program-crosswalk.proposed.csv` (all working years): "
              + ", ".join(f"{v} {k}" for k, v in counts.items())
              + ". Copy reviewed rows to `registry/program-crosswalk.csv` with status `approved by <name> <date>`.", ""]

    lines += ["## Caveats on lines", "", "| Id | Years | Applies to | Caveat |", "|---|---|---|---|"]
    for r in caveats.table().itertuples():
        if caveats.is_global(r._asdict()):
            continue
        scope = " / ".join(filter(None, [r.match_item, r.match_group, r.match_program])) or "all lines"
        lines.append(f"| {r.caveat_id} | {r.years} | {scope} | {r.caveat} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="bpa")
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="Run checks and all analyses into out/")
    b.add_argument("--repo", help="Path to the budgetpedia-toronto checkout")
    b.add_argument("--min-status", default="normalized", choices=readiness.LEVELS)
    b.add_argument("--base-year", type=int, help="Year for constant dollars (default: latest with a published CPI)")
    b.add_argument("--allow-proposed-crosswalk", action="store_true", help="Exploratory: use unreviewed spelling matches")
    b.add_argument("--ignore-checks", action="store_true")
    args = p.parse_args(argv)
    return build(args)


if __name__ == "__main__":
    raise SystemExit(main())
