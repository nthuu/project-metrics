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

Fetch data (writes `data/raw/<source>.json`, git-ignored; defaults `--from` Jan 1 this year, `--to` today):

```bash
.venv/Scripts/python fetch.py --from 2026-01-01 --to 2026-12-31 --sources azure,github,backlog,jira
```

Run notebook headless (all params are env vars; defaults team = first in `teams.yml`, month = current, dirs at repo defaults):

```bash
TEAM=team-a MONTH=2026-01 .venv/Scripts/python -m jupyter nbconvert --to notebook --execute analysis.ipynb --output-dir /tmp --output out.ipynb
```

## Architecture

Two-stage pipeline, local-only (no LLM/external analysis API):

1. **Fetch** — `fetch.py` calls REST APIs directly with `requests` (Azure DevOps, GitHub github.com, Backlog Nulab, Jira Cloud), maps raw API objects to a common record schema via `map_*` functions, and writes `data/raw/<source>.json`. PR sources (`azure`, `github`) hold `{"prs": [...], "pr_comments": [...]}`; ticket sources (`backlog`, `jira`) hold `{"tickets": [...], "ticket_comments": [...]}`. Network/pagination helpers: `request_json` (retry on 429/5xx), `github_list`, `jira_comments`, `before_end`.
2. **Analyze** — `metrics/` holds pure, tested functions; `analysis.ipynb` is only a display layer calling `build_team_report`.

Data flow in `metrics/report.py::build_team_report`:
`normalize.load_all` (raw JSON → typed DataFrames, all timestamps UTC via `format="mixed"`) → filter to the team's scope → `classify.label_comments` (drops bots, assigns labels) → `join.attach_ticket_keys` (regex per team's project keys on PR title/description/branch) → `join.link_prs_to_tickets` → `difficulty.compute_difficulty` → `pr_metrics` / `comment_metrics` / `ticket_metrics` for each of the last `prev_months+1` months (`trend`) and the current month, plus `retro_points` and `examples`.

Key rules that span files:
- **Team scope** lives in `teams.yml` (members, Azure/GitHub repos, Backlog/Jira projects). Team ticket scope is **only** keys in `teams/<team>/tickets-YYYY-MM.csv` (column `key`), not every ticket in the team's projects — that list is also the completion-rate denominator.
- **Comment labels** (`blocker → major → minor → nit → question → praise → unclassified`) are first-match rules over `metrics/classify.KEYWORDS`; ASCII keywords match on word boundaries, Japanese/symbol keywords by substring. No match → `unclassified` (report shows its ratio). Edit the keyword table there.
- **Difficulty** is a transparent weighted sum (`metrics/difficulty.py`: points + 0.5×comments + lines/100 + files/10 + days/7); levels `<3` low, `<8` medium, else high. Azure PRs have no additions/deletions, so size medians ignore nulls.
- **Metrics bucketed by event date** (PR opened by `created`, merged by `merged_at`, comment by `created`, ticket closed by `closed`), not by fetch date. Timestamps compared in UTC.
- **No per-author tables or cross-team rankings** — reports are aggregate per team/month. Keep it that way; it is a deliberate anti-goal in the spec.
- Backlog: status ids 3 (Resolved) and 4 (Closed) count as `done`. Epic/Sub-task types are excluded from ticket metrics (`EXCLUDED_ISSUE_TYPES`).
- Notebook ends by writing labeled/processed frames to `data/processed/` (env `PROCESSED_DIR`).

Credentials come only from `.env` (`dotenv.load_dotenv()` in `fetch.main`; see `.env.example`); notebook and tests never read `.env`. `.env`, `data/`, `.venv/`, `.superpowers/` are git-ignored.

## Tests

`tests/test_*.py` are pure unit tests; `tests/fixtures/` holds a minimal team config + raw JSON + monthly CSV used by `test_notebook_smoke.py`, which executes `analysis.ipynb` via `nbconvert` with env overrides (`TEAM`, `MONTH`, `DATA_DIR`, `TEAMS_PATH`, `TEAMS_DIR`, `PROCESSED_DIR`). Connectors are tested through their `map_*` / pagination helpers — no live API calls.

Design and plan docs: `docs/superpowers/specs/`, `docs/superpowers/plans/`.
