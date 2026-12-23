# Budgetpedia Toronto: analysis layer

An independent analysis and public page built on [budgetpedia-toronto](https://github.com/HenrikBechmann/budgetpedia-toronto),
Henrik Bechmann's restatement of the City of Toronto's approved operating budgets.
It reads that repo's outputs, never writes to it, and rebuilds itself whenever they change.
It makes no decisions that belong to the restatement: where upstream hasn't settled something,
the page leaves it out or shows it with a note, and follows upstream once it's settled.
Nothing in this repo is a request to upstream: the open items in `registry/` only record how
this page treats things meanwhile, and upstream's restatement is the source of truth.

**The page:** https://freems88.github.io/budgetpedia-toronto-analysis/

## Why it can start before the budgets are final

Upstream already has a stable interface:

- `output/{year}.statement.csv`: the same statement lines in every restated year (Property tax and special levies, Direct service costs, ...).
- `output/{year}.normalized-budget.csv`: every row, with provenance, `adj_type`, `group` and `produced_on`.
- `data/summaries/`: Toronto CPI and population.

Analyses are written against that interface. When upstream re-runs `normalize_year.py` or adds 2019,
`python -m bpa build` picks it up. Checks fail loudly if the schema changes or a year is half re-run.

## How it stays current

`.github/workflows/build.yml` runs every day at 09:00 UTC, on every push to `main`, and on demand.
It checks out the latest upstream, runs `python -m bpa build`, and deploys `out/site/` to GitHub Pages.
If the contract checks fail (a statement line no longer equals the sum of its rows, a year is half
re-run, or a statement line we refer to by name is gone), the build fails and the live page stays as it was.

What still needs a person:

- When upstream settles an item in `registry/pending-decisions.csv`, delete the row (or edit it).
- Program, service and staff-position matches need nothing: they come from upstream's `mappings/codes.programs.csv`,
  `codes.services.csv` and `staff-positions.program-codes.csv`.
- Nothing for new years: each appears once upstream lists its spreadsheet as published, and the page's
  text, tiles and program table take their years from the data.

## Run locally

```sh
pip install -r requirements.txt
python -m bpa build --repo /path/to/budgetpedia-toronto          # or set BUDGETPEDIA_REPO
python -m bpa build --min-status published                       # only years with a published spreadsheet
```

Everything lands in `out/` (rebuilt each run):

| File | What |
|---|---|
| `summary.md` | First-pass read: readiness, first vs last year, caveats |
| `statement_panel.csv` | Year × statement line: nominal, constant dollars, per resident, YoY, share, caveat ids |
| `statement_real_per_capita.wide.csv` | The same, one column per year |
| `program_panel.csv` | Year × program × statement line, with `continuous` |
| `open-decisions/` | What upstream hasn't settled, our working assumption, and how the page treats it |
| `site/` | The public page with its data files, ready to deploy |
| `readiness.csv` | Each year's level: raw only → normalized → reviewed → published |
| `checks/` | Statement lines vs. sum of rows; `produced_on` consistency |
| `manifest.json` | Upstream commit, years used, base year |

## Layout

```
bpa/
  config.py        upstream path, expected columns, sign convention
  load.py          discover years; read statements, rows, working rows, CPI, population
  checks.py        contract checks: statement == sum of rows, balance ≈ 0, one produced_on per year
  readiness.py     year levels; analyses take --min-status
  measures.py      constant dollars, per resident, YoY, shares (estimated CPI/population are labelled)
  crosswalk.py     match programs and services across years by upstream's approved codes
  groups.py        who runs each program, and rates or taxes, from upstream's approved groupings
  functions.py     what the money is for, every year, from upstream's approved groupings of services
  staffing.py      pay per position, from upstream's staffing measures
  labels.py        rows whose label doesn't say what the money is for
  caveats.py       attach caveat ids to output lines
  analyses/
    statement_trends.py
    program_trends.py
  review.py        open upstream decisions → out/open-decisions/
  page.py          data files for the public page (published years only)
  card.py          the link preview image, drawn from the page's data
site/              the public page (index.html, assets/dash.js); data is added by the build
artifact/          the same page as a claude.ai Data artifact (snapshot)
registry/          hand-kept tables (judgements, not code)
  year-status.csv        review status the code can't see
  caveats.csv            known problems → which years/lines they touch
  part-context.csv       what other public documents say about a vaguely labelled expense
  vague-labels.csv       the City's labels that say little, for the page's section on them
  expense-parts.csv      plain labels for what each kind of expense buys (latest year)
  pending-decisions.csv  what upstream hasn't settled, and how the page treats it meanwhile
```

## Rules carried over from upstream

- Approved budgets, not spending.
- Keep `amount` as published (revenue negative). `value` flips revenue to positive for reading.
- A name mapping is a judgement, and it's upstream's: only its approved program and service codes are used.
- Lines missing from a year stay blank, not zero. Program trends are limited to `continuous` programs, those in every year.
- Every figure carries its caveat ids; global caveats head the summary.

## Licences and credit

**Our own work is public domain** ([CC0 1.0](LICENSE)): the code, the page's design and wording, and our notes in `registry/`.
Use it for anything. No credit needed.

**The data isn't ours**, and neither are the wording and groupings that come from Budgetpedia. If you reuse those, keep these credits:

- **Restated budgets:** Budgetpedia (Henrik Bechmann), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
  This project rearranges them and adds inflation and population adjustments; it doesn't change them.
- **The City's data:** Contains information licensed under the [Open Government Licence – Toronto](https://open.toronto.ca/open-data-licence/).
- **Statistics Canada:** price index and population adapted from tables 18-10-0005-01 and 17-10-0155-01, under the
  [Statistics Canada Open Licence](https://www.statcan.gc.ca/en/terms-conditions/open-licence). This does not constitute an
  endorsement by Statistics Canada of this product.

Neither the City of Toronto nor Budgetpedia has reviewed or endorsed this project.
