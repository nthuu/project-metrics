# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

All commands run from repo root with the local venv (Windows: `.venv/Scripts/python`):

```bash
python -m venv .venv && .venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python -m pytest -q                       # full suite
.venv/Scripts/python -m pytest tests/test_report.py -v  # one file
.venv/Scripts/python -m pytest tests/test_report.py::test_ticket_metrics_completion_and_open_long -v
```

Fetch data (writes `data/raw/<team>/<source>.json` per team, git-ignored; defaults `--from` Jan 1 this year, `--to` today):

```bash
.venv/Scripts/python fetch.py --from 2026-01-01 --to 2026-12-31 --sources azure,github,backlog,jira
# restrict to one or more teams (comma-separated):
.venv/Scripts/python fetch.py --team team-a,team-b --sources github,jira
```

Generate report (defaults: team = first in `teams.yml`, month = current, dirs from env `DATA_DIR`/`TEAMS_PATH`/`TEAMS_DIR`/`PROCESSED_DIR`/`REPORTS_DIR` at repo defaults):

```bash
.venv/Scripts/python report.py --team team-a --month 2026-01
```

Generate demo data and run the report on it (no real credentials needed):

```bash
.venv/Scripts/python make_demo_data.py --out demo --teams 2 --months 6 --seed 42
DATA_DIR=demo/raw TEAMS_PATH=demo/teams.yml TEAMS_DIR=demo/teams PROCESSED_DIR=demo/processed REPORTS_DIR=demo/reports .venv/Scripts/python report.py --team team-1 --month 2026-12
```

## Architecture

Two-stage pipeline, local-only (no LLM/external analysis API):

1. **Fetch** — `fetch.py` calls REST APIs directly with `requests` (Azure DevOps, GitHub github.com, Backlog Nulab, Jira Cloud), maps raw API objects to a common record schema via `map_*` functions, and for each selected team writes `data/raw/<team>/<source>.json` (teams fetched independently, no shared raw file). PR sources (`azure`, `github`) hold `{"prs": [...], "pr_comments": [...]}`; ticket sources (`backlog`, `jira`) hold `{"tickets": [...], "ticket_comments": [...]}`. Connectors take credentials and an optional `http` adapter as parameters (read from env only in `main`); shared helpers: `request_json` (retry on 429/5xx), `fetch_window`, `github_list`, `jira_comments`, `before_end`.
2. **Analyze** — `metrics/` holds pure, tested functions; `report.py` is the CLI: it imports `build_team_report`, `write_processed_csvs`, `write_html_report`, `write_excel_report`, `available_months`, `list_teams`, nothing from the pipeline internals, and prints a summary + retro lines. Beside CSVs and HTML it writes Excel `reports/<team>-<suffix>.xlsx` (suffix `<month>` for a single month or `<from>_<to>` for a range; 6 sheets: `1 Tổng quan` (dashboard: 5 native charts over trend months + monthly summary table `Table1Monthly` + top-10 repeated comments by month `Table1Repeated`), `2 Ticket`, `3 Ticket theo tháng`, `4 PR x Ticket`, `5 Comment`, `6 Phân loại comment`; the old `3 Nhật ký comment` sheet was dropped because `5 Comment` covers it with label + phase).

Data flow inside `metrics/report.py::build_team_report(team, from_month, to_month=None, ...)` (the report module is the pipeline seam):
`normalize.load_all` (raw JSON → typed DataFrames, all timestamps UTC via `format="mixed"`, comment frames get `is_bot`) → scope via `config.team_sources` + `config.ticket_keys_by_month` (`to_month is None` = single-month legacy with trend `config.months_window(from_month, prev_months + 1)`; `to_month` set = range mode with months `months_between(from_month, to_month)`) → `classify.filter_comments` (one filter: drops bots, adds `label` + `phase`, keeps empty-body comments with `label=None`/`phase=None` for review timing) → `join.attach_ticket_keys` → `join.link_prs_to_tickets` → `difficulty.compute_difficulty` → private `_pr_metrics` / `_comment_metrics` / `_ticket_metrics` per month; range mode also computes `current` over `[start of from_month, start of month after to_month)` with `in_list = len(union keys)`. Returns `{team, from_month, to_month, months, current, trend, retro, examples, repeated, repeated_by_month, month_keys, month_keys_by_month, links, frames}` (no `month`; `months` = trend months; `month_keys` = scope keys of the period; `repeated_by_month` = `{months, by_month: {ym: {comment_count, group_count}}, items (top 10, each with per-month counts), comment_count, group_count, min_count}` computed over the whole trend window, while `repeated` stays scoped to the report period); `frames` are the scoped/labeled frames that `write_processed_csvs(report, out_dir)` exports through `write_csv_safe` (comment CSVs include `phase`); `month_keys_by_month` (dict ym → set) and `links` (ticket_key/pr_source/repo/number) feed the Excel sheets.

Key rules that span files:
- **Team scope** lives in `teams.yml` (members, Azure/GitHub repos, Jira projects; Backlog needs no project config because it is fetched by ticket ID). Team ticket scope for a month = keys in `teams/<team>/tickets-YYYY-MM.csv` (column `key`) ∪ ticket keys attached to PRs created or merged in that month (dedupe, uppercase; `report._pr_ticket_keys_in_month`). Every ticket metric (closed, open-too-long, difficulty, lead time) is scoped to that month's list; the list length is the completion-rate denominator. Missing month files mean no keys (`config.ticket_keys_by_month`). `fetch.py` extracts keys from active PRs in `--from..--to` (`fetch._pr_ticket_keys`, runs PR sources before ticket sources) and adds them to that team's `ticket_keys` for Backlog/Jira key lookups. Recognized prefixes come from `jira.projects` plus the prefixes of CSV ticket keys (Backlog has no `projects` config; `fetch_backlog` fetches only those IDs via `GET /issues/{key}`). Per-team fetch keeps only PRs authored by team members: `members[].github` login for GitHub, `members[].azure` `uniqueName` for Azure (case-insensitive; `fetch_github`/`fetch_azure` `authors` kwarg, empty set = no PRs). Ticket scope is unchanged: monthly CSV keys plus keys from those fetched PRs. `build_team_report` reads `data_dir/<team>/` when it exists, else `data_dir` (flat layout, used by fixtures and demo data).
- **Comment labels** (`blocker → major → minor → nit → question → praise → unclassified`) are first-match rules over `metrics/classify.KEYWORDS`; ASCII keywords match on word boundaries, Japanese/symbol keywords by substring. No match → `unclassified` (report shows its ratio). Edit the keyword table there.
- **Report period & CLI**: `--month` (env `MONTH`) = single-month legacy (trend `prev_months+1`, retro compares previous month, filename `<team>-<month>.*`); `--from-month`/`--to-month` (envs `FROM_MONTH`/`TO_MONTH`, inclusive) = range mode (scope = union of monthly lists, `current` aggregated over the period, trend = period months, `retro` `prev=None`, filename `<team>-<from>_<to>.*`, or `<team>-<month>.*` when from == to). `--month` cannot be combined with from/to. No month flags = range from `config.available_months(team, teams_dir)` first..last (CSV `tickets-YYYY-MM.csv`, fallback current month); giving only one bound fills the other from that CSV range. HTML/Excel take bounds from `from_month`/`to_month` and Sheet 2 from `trend`; visible copy uses "kỳ"/"period" in both modes, header/title stays "Tháng/Month" only when `from == to`.
- **Comment phase** (`investigation → estimation → design → implementation → test → release`, fallback `unknown`) is a second, independent first-match rule over `metrics/classify.PHASE_KEYWORDS` (`PHASES`, `PHASE_UNKNOWN`); same `_match` word-boundary/substring rule. Empty/emoji body → `None`. `unclassified` (label) and `unknown` (phase) are separate; edit the same way.
- **Difficulty** is a transparent weighted sum (`metrics/difficulty.py`: points + 0.5×comments + lines/100 + files/10 + days/7); levels use `DIFFICULTY_LOW = 3.0` / `DIFFICULTY_HIGH = 8.0`. Azure PRs have no additions/deletions, so size medians ignore nulls.
- **Metrics bucketed by event date** (PR opened by `created`, merged by `merged_at`, comment by `created`, ticket closed by `closed`), not by fetch date. Timestamps compared in UTC. PR comments join PRs on `(source, repo, pr_number)`; links join on `(source, repo, number)`. Azure repo identity is `project/repo` (fetch emits it; `report._matches_azure_repo` accepts pinned `project/repo`, bare `repo` matches any project's repo of that name, `*` matches all). Azure/GitHub default is wildcard `*`: omitting `azure`/`github` or `repos` in `teams.yml` makes `fetch_azure` list every repo in each `AZURE_PROJECT` (`GET /_apis/git/repositories`) and `fetch_github` list every repo in each `GITHUB_ORG` (`GET /orgs/{org}/repos`); the team report then includes all repos of that source. Explicit `repos: []` opts a team out; fetch only enumerates on explicit `"*"` in the repo list. `fetch.py --team a,b` filters fetched teams/sources/ticket keys.
- **Single comment filter**: `filter_comments` drops bots once and adds `label` + `phase`; flow metrics (first review, comments/PR) use all non-bot comments (including empty-body reviews), quality metrics (`comment_metrics`, `examples`) use only rows with a `label`; Excel sheets 5–6 use rows with a `label` inside the report period.
- **No per-author tables or cross-team rankings** — reports are aggregate per team/month. Keep it that way; it is a deliberate anti-goal in the spec.
- Backlog: status ids 3 (Resolved) and 4 (Closed) count as `done`. Epic/Sub-task types are excluded from ticket metrics (`EXCLUDED_ISSUE_TYPES`).
- `report.py` calls `write_processed_csvs(report, PROCESSED_DIR)` (default `data/processed/` env `PROCESSED_DIR`), `write_html_report(report, REPORTS_DIR)` and `write_excel_report(report, REPORTS_DIR)` (default `reports/` env `REPORTS_DIR`). `metrics/html_report.py` renders one self-contained HTML per team/period (single month or range; inline CSS/JS/SVG charts, no CDN/URLs, every data cell escaped via `_esc`/`_cell`); `tests/test_html_report.py` pins self-containment, escaping and missing values.
- `metrics/excel_report.py` (`openpyxl`, write-only, no formulas) writes `reports/<team>-<suffix>.xlsx` from `report` only: `1 Tổng quan` dashboard with 5 native openpyxl charts (combo bar+line for ticket/PR/repeated, line for processing time, stacked bar for blocker/major) referencing the monthly summary table `Table1Monthly`, plus `Table1Repeated` top-10 repeated comments × months (header-only + auto_filter when no repeated groups; note row when >10 groups); the other sheets are `2 Ticket`, `3 Ticket theo tháng`, `4 PR x Ticket`, `5 Comment`, `6 Phân loại comment` (one Excel Table each; header-only + auto_filter when a sheet has no data rows; `6 Phân loại comment` keeps its zero rows + `Tổng` but skips the Table when no comments), no author/assignee/reporter columns anywhere, timestamps as naive UTC datetimes with `(UTC)` headers, missing values as blank cells. Every string cell starting with `CSV_FORMULA_PREFIXES` is forced to text (`data_type="s"`), illegal XML control chars are stripped, strings are truncated to 32767; `tests/test_excel_report.py` pins these, dashboard tables/charts, sheet scoping/sorting/counts, and the empty-report shape.

Credentials are resolved by `metrics.config.resolve_env()`: machine environment variables win; missing or empty values fall back to `.env` (see `.env.example`). Notebook and tests never read `.env`. `.env`, `data/`, `.venv/`, `.superpowers/`, `reports/`, `demo/` are git-ignored. `make_demo_data.py` writes deterministic fake raw data/teams/ticket CSVs into any `--out` dir for end-to-end runs without credentials.

## Tests

`tests/test_*.py` are pure unit tests; `tests/fixtures/` holds a minimal team config + raw JSON + monthly CSV used by `test_report_cli.py`, which runs `report.py` as a subprocess with env dir overrides (`DATA_DIR`, `TEAMS_PATH`, `TEAMS_DIR`, `PROCESSED_DIR`, `REPORTS_DIR`) and asserts CSV + HTML + XLSX outputs. Connectors are tested through their `map_*` / pagination helpers — no live API calls.

Design and plan docs: `docs/superpowers/specs/`, `docs/superpowers/plans/`.
