import csv
import datetime as dt
from pathlib import Path

import yaml


def load_teams(path="teams.yml") -> dict[str, dict]:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)["teams"]


def load_ticket_keys(team: str, year_month: str, teams_dir="teams") -> set[str]:
    path = Path(teams_dir) / team / f"tickets-{year_month}.csv"
    keys = set()
    with open(path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            key = (row.get("key") or "").strip().upper()
            if key:
                keys.add(key)
    return keys


def unique_sources(teams: dict) -> dict:
    def collect(kind: str, field: str) -> list[str]:
        out = set()
        for team in teams.values():
            out.update((team.get(kind) or {}).get(field) or [])
        return sorted(out)

    return {
        "azure_repos": collect("azure", "repos"),
        "github_repos": collect("github", "repos"),
        "backlog_projects": collect("backlog", "projects"),
        "jira_projects": collect("jira", "projects"),
    }


def team_size(team_cfg: dict) -> int:
    return len(team_cfg.get("members") or [])


def months_between(start: dt.date, end: dt.date) -> list[str]:
    months = []
    y, m = start.year, start.month
    while (y, m) <= (end.year, end.month):
        months.append(f"{y:04d}-{m:02d}")
        m += 1
        if m > 12:
            y, m = y + 1, 1
    return months
