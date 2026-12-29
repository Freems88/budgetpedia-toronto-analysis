# Budgetpedia Toronto analysis

An independent analysis and public page built on Henrik Bechmann's
[budgetpedia-toronto](https://github.com/HenrikBechmann/budgetpedia-toronto), his restatement of the
City of Toronto's approved operating budgets.

- **Repo:** https://github.com/Freems88/budgetpedia-toronto-analysis (public, branch `main`)
- **Public page:** https://freems88.github.io/budgetpedia-toronto-analysis/
- `README.md` has the layout, outputs table and licences. This file has the rules and working notes.

## The one rule

We analyze Henrik's outputs. We never redo or second-guess his normalization, and we never give him work:
no messages, questions or requests to him, and nothing on the page framed as asks of him.
Where upstream hasn't settled something, the page leaves it out or shows it with a note, and follows
upstream once it's settled. Everything else that's settled goes on the page.

## How the pieces fit

1. `upstream/` (git-ignored) is a read-only clone of his repo. Never edit it. Refresh with
   `git -C upstream pull`. On Windows clone it with `git -c core.longpaths=true clone --depth 1 ...`.
2. `python -m bpa build` reads `upstream/output/`, runs contract checks, and writes `out/` (git-ignored):
   - `out/checks/`: each statement line must equal the sum of its rows; one `produced_on` per year;
     every statement line we look up by name must exist (`line_names`: `LINE_NAMES` in `bpa/config.py`, the names in
     `caveats.csv`, and the line ids in `site/index.html`). When upstream renames a line, update the name in each.
     A failure stops the build.
   - `out/summary.md`, `statement_panel.csv`, `program_panel.csv`: analysis outputs (all normalized years).
   - `out/open-decisions/`: what upstream hasn't settled, our working assumption, how the page treats it.
   - `out/site/`: the deployable page plus `data/*.json` (published years only).
3. `.github/workflows/build.yml` does the same daily at 09:00 UTC, on push to `main`, and on demand
   (`gh workflow run build.yml`), then deploys `out/site/` to GitHub Pages. A failed check deploys nothing.

## Hand-kept tables (`registry/`)

These hold judgements, not code. Keep them in step with upstream's `notes/known-data-problems.md`,
`sessions/agenda.md`, `README.md` and `data/products/revisions.csv`.

| File | What | When to edit |
|---|---|---|
| `pending-decisions.csv` | Items upstream hasn't settled (H ids). `page_treatment` is `excluded` or `shown with note`. `public_text` is what the page says; empty means internal-only. | Delete a row when upstream settles it. Keep `public_text` in plain language, with no brief ids. |
| `caveats.csv` | Known limits (K ids), matched to years and statement lines. `pending` links a K to the H item that replaces it on the page. Rows with no years and no matches are global. `match_service` holds upstream's service codes: it puts the note beside that service (and its group in "How each kind of service has changed"). A row with only `match_service` never attaches to a statement line or a program. | When upstream records a new data problem that touches a statement line. |
| `year-status.csv` | Review status the code can't see. "Published" comes automatically from upstream's `revisions.csv`. | When upstream reviews a year. |
| `reconciliation-steps.csv` | A plain label for each of upstream's reconciliation step ids (C01, J04 …), so steps with one purpose show as one bar in the walk. Amounts and reasons are upstream's. | When upstream adds a step id: the build prints it and shows it as "Other" until it has a label. |
| `expense-parts.csv` | Plain labels for the City's own labels inside Direct service costs, Outsourcing and Grants and transfers, for the latest year. The first rule that matches a row wins, and the rest is "Everything else". `note` shows when a part is opened. | When the build prints that a rule matched no rows (the City renamed a label), or "Everything else" gets large. |
| `other-revenue-parts.csv` | Plain labels for upstream's grouping rules inside "All other revenue", every year. A rule counts only when its rows have the City sub-category beside it. The row with no rule is the note for "Everything else". | When the build prints that a rule matched no rows. |
| `vague-labels.csv` | The City's labels that don't say what money buys or where it comes from, for "What the City's labels don't tell you". `commitment_items` lists every spelling, split by `;`. | When the build prints that a label matched no rows, or a new vague label gets large. |
| `parking-notes.csv` | What a reader needs to compare the parking ticket years. `costs_include_support` is `yes` where the costs also cover other programs' ticket work (2019), so that year isn't compared on what is left. | When upstream's parking table for a year changes, or a new year is added. |
| `part-context.csv` | What other public documents (such as the TTC's budget report) say about a part in `expense-parts.csv`, for one year, with links. Say plainly when a document doesn't confirm that a cost is in the City's row. Left out by the build when the year or the program's amount no longer matches. | When the build prints that it left one out, or a new document explains a vague label. |
| `reserve-funds.csv` | Reserve funds that upstream's page gives in a sentence, not a table. Each has a quote, and is dropped when the quote leaves upstream's page. | When upstream traces a corporate draw in prose. |

## The page

- Source: `site/index.html` (styles, markup, page scripts) and `site/assets/dash.js` (a small runtime that loads
  `data/*.json`, runs `dash.calc`, and redraws `[data-draw]` elements). Data comes from `bpa/page.py`.
- Years, tiles, the program table and captions all take their years from the data. Don't hard-code years.
- Signs in the page data: revenues and the operating surplus are positive; reserve draws show as a positive
  "Drawn from reserves".
- The series color is the dataviz reference palette's slot 1: `#257de0` on light and `#338ced` on dark. Slot 2, orange
  (`#f47230` / `#e76624`), is only for "Programs" in the reserve draws charts and "Everything else" in "Who makes the surplus".
  Both are validated, and an earlier custom teal failed the check.
- Style: a sticky toolbar holds the section links and the amounts toggle. Figures use the sans font with lining,
  tabular digits (Georgia's old-style digits looked uneven); the serif is kept for the page title only.
- Section order: the money (revenues, expenses, surplus), who gets it (who runs it, programs, what changed), then vague labels, the walk
  from the City's totals and the notes. The header links to the walk. Each section opens with a
  finding, then how to read the chart, then the chart. Keep findings beside the chart they're about, not after a long table.
- Headline tiles each carry a small trend line. Small-multiple grids pick a column count that leaves no card alone
  in the last row.
- "Where the money comes from" leads with the latest year's sources on one shared scale with their shares; the
  own-scale cards follow as "Each source over time". The breakdown of all other revenue comes last there, because it is the small mixed line.
- "Where the money goes" (`bpa/functions.py`, `data/functions.json`, every year upstream has grouped) leads the expenses section with expenses by kind of
  service, in either of upstream's approved groupings (`mappings/lens-groupings.csv`, which names each grouping's file and whether it goes by service or by program).
  toronto.ca's menu comes first because its headings are plain; Budgetpedia's own groups are the other button. It adds up to the
  statement at build. Groups under 1% are folded into "Smaller groups". "What it buys" (expenses by kind) and "What's inside each
  kind" follow. Don't place services ourselves.
- "How each kind of service has changed" follows the same grouping buttons across all years. toronto.ca's menu places a service by its code, which
  survives renames and moves, so a group means the same thing every year. Budgetpedia's groups place whole programs (since 2026-12-25), so a service
  that moves to another program can change group. `service-functions.budgetpedia.csv` is retired upstream: don't read it. A note shows beside a group only when the services it
  names move that group by 1% or more. "Smaller groups" also holds groups that ended before the latest year.
- The World Cup sentence in `find-services` appears only while a group is named for it, and links K23. Drop K23 from the sentence if the id changes.
- The build adds a content hash to the page's `dash.js` link, because a browser that kept an old `dash.js` left new sections blank.
- "What's in all other revenue" (`data/other_revenue.json`): the parts of that line, latest year as bars with the first year's
  amount beside them. It can go across years because it uses upstream's own grouping rules, not the City's labels.
- "Parking tickets" (`bpa/parking.py`, `data/parking.json`) is a closed block under "What's in all other revenue", not in the menu;
  a link to `#parking` opens it. It reads upstream's "Parking tags as a whole" table on each yearly page.
  They are the City's figures from budget books and briefing notes, not sums of rows, and they overlap other lines. A year
  whose table can't be read is left out and printed.
- Links to upstream's page and Google Sheet per year (`data/links.json`) come from its README's list.
- Labels with a stray "z" or "x" in front are cleaned on load (`_display_labels` in `bpa/load.py`) from upstream's approved
  `mappings/display-labels.csv`. Don't clean labels ourselves.
- "Where the surplus goes" leads with a waterfall per year: surplus, plus reserve draws, an "Available to use"
  subtotal, then each use, to $0. "Put into reserves" goes last so it doesn't read as the same money as the draws. It
  takes every Internal transfers item except the two net lines, with "Contributions from reserves" added back; that
  ties in every year 2020 to 2026 (2021 includes the two Parking Authority lines). "As a flow" switches to a sankey:
  sources (surplus, reserve draws, Parking Authority lines) pool in one middle node, then split into the uses. Keep the
  pool: the data doesn't say which source paid for which use. Nodes get room for their labels; flows stay to scale.
- Bigger groups (`bpa/groups.py`) use upstream's approved groupings only: `mappings/program-organization.csv` (who runs a program)
  and `filters.csv` / `program-filters.csv` (rate-supported or tax-supported). A program missing from the first is printed and
  shown as "Not grouped yet". Don't group programs ourselves.
- The warning about comparing "Put into reserves" across years (`find-uses`) picks its years by note id, K12 and K13. Don't use
  every note on the line: K19 covers all years and once stretched K12's range to 2023.
- "Who makes the surplus" (`data/surplus_by_funding.json`, every year): the rate-supported programs (Water, Solid Waste, Parking
  Authority) against everything else. It has to count charges between divisions: they cancel city-wide, but Water and Solid Waste pay
  about $0.1B a year net, so leaving them out moves the split. The parts tie to the statement at build. In 2026 the tax-supported side is about zero
  (−$19.4M), and K16's interest estimate could tip it either way, so the page says "about even". Don't call that side "paid for by taxes":
  property and land transfer tax are under half of its revenue.
- "Who runs it" (`data/organization.json`, latest year only, because the City's areas change): expenses by City area and agency,
  split into own revenues and what is left to cover. Same basis as the program table (no charges between divisions). Rate-supported
  programs and city-wide accounts are left out and named in the note. Upstream's areas follow each budget book; the mayor's
  November 2026 reorganization first shows in the 2027 budget.
- "Who draws from reserves" (under the surplus waterfall, follows its year picker), from `data/reserves.json`: stacked
  columns by year, then the year's draws. Both split into "City-wide accounts" (rows whose `service` is the City's own
  "Corporate Accounts": Non-Program Revenues, Non-Program Expenditures, Capital & Corporate Financing) and "Programs"
  (top 8 plus the rest). Don't list the city-wide accounts as programs. Programs are named as that year's file names
  them (no matching across years), and the build fails if the parts don't tie to the statement.
- Selecting a city-wide account shows its reserve funds. Upstream's data rows don't name a fund, but its yearly pages
  (`docs/{year}-budget-restated.md`, "What it holds" tables) trace some corporate rows to funds, and `bpa/funds.py`
  reads those tables. They exist for 2019 to 2024, partly for 2025 (one sentence, in `registry/reserve-funds.csv`), and
  not for 2026. New tables upstream are picked up by the daily build. A table that doesn't agree with the data is left out
  and printed in the build log. Never match funds ourselves from the City's PDFs. The rest shows as "Not traced to a fund".
  In `reserves.json`, kind `fund` rows are parts of kind `program` rows: never sum the two together.
- The program detail also has a Reserves table (drawn / put in).
- Latest year only, from `data/latest.json` (every program, checked against the statement at build): "Which programs it goes to"
  (federal, provincial, user fees), "What's inside each kind" (parts of the three large expense groups, each opening to its
  programs), and the program table's default "All programs" view. One year needs no name matching.
  Don't extend these across years: the City's labels change. City-wide accounts are listed but tagged.
- "What the City's labels don't tell you" (`bpa/labels.py`, `data/labels.json`): "Other Expenses" by program, latest and first year,
  then four other vague labels for the latest year. Only "Other Expenses" goes across years, because every year's file uses that exact
  label. Keep the line saying a vague label doesn't mean money is hidden or misspent, and that spending is not all from taxes. The TTC
  note comes from `part-context.csv`. A chart that follows the amounts toggle must be in the redraw list near the top of the page scripts.
- Staff positions (`bpa/positions.py`, `data/positions.json`), from upstream's `data/summaries/{year}.staff-positions.csv`: a
  column in the "All programs" view and a section in each program's detail. Add up only `total` and `book only` rows.
  A row is tied to its program by upstream's approved `mappings/staff-positions.program-codes.csv`; the TTC's two lines share
  one figure. Non-Program Expenditures' positions are Parking Tag Operations, and the page says so. Toronto Atmospheric Fund
  (2019) has a code but no budget rows that year, so the build prints it and it counts only in the City's total. 2023 is staff's recommendation. Compare totals across years, never the operating or capital split. For cost
  per position use upstream's own measure (next item), never one of ours. The 2019 to latest sentence leaves out the
  conservation authority, which only 2019 counts.
- Pay per position (`bpa/staffing.py`, `data/staffing.json`), from upstream's `output/staffing.csv`: a section in each program's detail and one
  City-wide sentence in `find-staff`. The counts, estimates and reasons for no figure are upstream's. Don't rank programs by it or add it to the
  program table: upstream says it compares a program with itself over time, not with others. The City-wide figure adds up pay and positions first, then
  divides, over the rows marked `in_group_totals`. From 2020 the TTC's two programs share one figure, and in 2022 the Housing Secretariat and Shelter do. A year that stops agreeing with the
  budget rows is left out and printed. Support per position is in the file but not on the page.
- Programs are matched across years by upstream's approved codes (`bpa/crosswalk.py`, from its `mappings/codes.programs.csv`):
  a rename keeps its code, a created or split unit gets a new one. Names shown are upstream's display name for the latest year
  (such as "TTC Conventional"); use them in `match_program` and `part-context.csv`, and the build fails on a `match_program`
  it doesn't know. A new name with no code yet is printed and stands alone. Never add matches ourselves.
- Services inside a program are matched the same way (`crosswalk.services`, from `mappings/codes.services.csv`) and shown under
  the latest name, with "Was:" for the City's earlier names (`listed_as`). A service that moved to another program keeps a line
  in each. A code follows the name, not what the service holds.
- "Services moved" (`data/moves.json`) comes from upstream's `mappings/program-scope-changes.csv`. It lists service names without
  amounts, and some moved only in part or with almost no money, so the build looks up what arrived in the new program.
- The program table's "Change since" view has only the programs that are in every year (51 of 59). In
  `program_detail.json` those have every year, and all other programs have the latest year only.
- Program table has a trend column (every year, own scale from zero). It replaced the separate grid of program
  charts, which listed the same programs again.
- Every-year tooltip (`yearsTip` in `site/index.html`): small bars for every year, on rows that show only one or two years up front.
  Used by both program table views, "What drove the change" (the two compared years are darker), the latest year's revenue sources,
  "What's in all other revenue" and "Other Expenses" by program. Use it only where a line means the same thing every year, so not on the
  latest-year-only charts or "Who draws from reserves". A year without the line shows a dash. The row's label carries the same numbers.
- Program table: columns sort (names A to Z first, numbers largest first). Selecting a program opens a detail row
  from `data/program_detail.json`: expenses by upstream's group, the program's own revenues, and expenses by the
  City's service (matched by upstream's codes). It sums to the table's totals. Only caveats with a
  `match_program` show in the detail, because a line-wide caveat is about rows that may be in any program. The same notes are linked beside the
  program's name in the table. K15 (City Planning's 2026 drop)
  follows upstream's `city-planning-2026` trend note, which cites the City's budget books for what moved.
- Program table: % bars are capped at 100%, with a › past that, and there's a dollar-change column beside them.
  That's because growth from small bases (Housing Secretariat, +6,000% from 2020) would otherwise set the scale.
- "What drove the change" has an Expenses | Revenues | Net of program revenues toggle. Net is a program's expenses
  less its own revenues (from `growth.json`, no new data). Property tax and other general revenue sit in the unmatched
  bar, so the page labels it "General revenue and programs not in every year" and says why it's large and negative.
- Link preview card: `bpa/card.py` draws `out/site/assets/card.png` (1200×630) on every build from `statement.json`:
  the latest year's revenue by source. It uses the font inside Pillow, so there is no font file to keep. The `og:` tags
  in `site/index.html` need absolute URLs, so change them if the page moves. Apps cache previews, so old shares can lag.
- Test locally with `python -m http.server 8765 --bind 127.0.0.1 --directory out/site`.
- GitHub Pages caches about 10 minutes, so a fresh deploy can briefly look stale in a browser.
- Credits in the page footer are required by the licences (Budgetpedia CC BY 4.0, Open Government
  Licence – Toronto, Statistics Canada). Keep them, and keep the statement that neither the City nor Budgetpedia has endorsed it.
- Our own work is CC0 (public domain, no credit needed). Don't add a notice asking for credit to us. CC0 can't cover
  the data or anything of Budgetpedia's, so don't describe the whole repo or page as public domain.
- `artifact/index.html` is an older snapshot of the page for a claude.ai Data artifact. It isn't kept up to
  date, and signed-out readers can't see its numbers, so the GitHub page is the public one.

## Known facts worth not rediscovering

- Upstream's statement lines are the comparable layer across years. Its README warns against comparing
  the City's own categories line by line.
- 2019 to 2021 count Toronto Water's and Solid Waste's surplus as contributions to reserves, while 2022 on
  counts it as To capital (K12). So the 2021→2022 change in those two lines is mostly a labelling change. Upstream decided to follow the
  City's label (pbrief-009), so this is a permanent note.
- Statistics Canada's price index and population stop at 2025. 2026 reuses 2025's values and is marked "est.".
  This will clear itself when Statistics Canada publishes in January.
- Git identity is set per repo: Freems88 with the GitHub no-reply email. Don't use any other email.

## Open items (as of 2026-12-29)

1. Upstream's all-years update (pbrief-009, output rebuilt 2026-12-20) settled H04, H05, H06 and H08, and those rows
   are gone. H03 (program names) was settled on 2026-12-21 by its program codes (pbrief-010), so nothing is open. Its final review passed and the new spreadsheet revisions are published
   (2026-12-20). On 2026-12-21 upstream renamed "Property tax" to "Property tax and special levies" in every year, with no
   amount changed (cbrief-034). Its approved groupings by organization and by funding are on our page (see `bpa/groups.py`).
   On 2026-12-22 upstream approved codes for services and for the City's categories, staff-position matches, trend notes
   (`mappings/trend-notes.csv`), and groupings by function for 2026. We use the service codes and the staff matches. K10, K12 and
   K13 say what the trend notes say; its internal charges note doesn't touch our program tables, which leave those charges out.
   Later that day it approved six
   notes for services and programs, which are our K22 and K24 to K28, and placed the 2019 to 2025 services in both function groupings (pbrief-015).
   Our amounts in K24, K25 and K28 leave out charges between divisions, as our tables do. Upstream's notes include them (its "Internal
   charges" line), and each of the three says so. Don't mix the two.
   On 2026-12-23 upstream put its dashboard live (budgetpedia.ca/dashboard, linked from our credits) and answered all 26 of our caveats
   (`sessions/pbrief-016-outside-caveats.md`). Our figures agreed. K07 moved to User fees and licences, where upstream's statement has that row.
   K15 and K23 follow its new trend notes. The World Cup is $190.0M in K23 (the City's whole budget for it) but $187.1M in our charts (the rows
   that name it, without charges between divisions). Its 13 staff counts for 2020 and
   2021 now come from the City's budget notes, not estimates (cbrief-051).
   On 2026-12-24 we compared all of its trend notes and "Weak points" with our caveats and added K29 (child care agreement), K30 (draws from
   restricted funds) and K31 (Toronto Hydro). Left out on purpose, because they don't move the surplus and are under 0.5% of a total: property tax
   the City may pay itself (about $50M a year), and developer tax grants counted as expenses ($29M to $51M). Its trend notes on
   the City's own categories (gapping, WSIB, police allowances) don't touch any line we show across years. Its CLAUDE.md now says to keep
   `output/` and `mappings/` stable because our page reads them.
   On 2026-12-25 upstream moved its own function groups from services to whole programs, which broke our daily build from 2026-12-26 to 2026-12-29.
   On 2026-12-29 we followed it and added K32 (shelter's federal money) and K33 (court fines) from its new trend notes.
   Coming next: upstream's audit (pbrief-021, cbrief-072) will change its statements in every year. Reserve draws now counted as revenue become
   transfers (its "cash rule"), except the provincial gas tax, and the surplus falls by 1.3% to 4.6% a year. It isn't on upstream's `main` yet, so we show
   the published figures. When it lands, expect to recheck the amounts in `caveats.csv`, `LINE_NAMES`, `reconciliation-steps.csv`, the parts tables
   and the surplus findings.
   The page's "What isn't settled yet" and "Left out for now" blocks hide themselves when empty.
2. Workflow actions are on Node 24 majors (checkout v7, setup-python v7, upload-pages-artifact v5, deploy-pages v5).
   upload-pages-artifact v4+ skips hidden files; `out/site` has none, so keep it that way.
3. Built: the walk from the City's published totals (`data/walk.json`) and "What drove the change"
   (`data/growth.json`: each Revenues/Expenses group line by program, with programs not in every year summed into one row).
   The build fails if either doesn't tie to the statement. The bar for programs not in every year is about $0.28B of
   2020→2026 expense growth, down from about $1.9B before upstream's program codes. The functional view, from
   upstream's groupings approved on 2026-12-22, leads the expenses section.
