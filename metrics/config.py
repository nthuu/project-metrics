import csv
import datetime as dt
import os
import re
from pathlib import Path

import yaml
from dotenv import dotenv_values

ENV_KEYS = [
    "AZURE_ORG", "AZURE_PROJECT", "AZURE_PAT",
    "GITHUB_ORG", "GITHUB_TOKEN",
    "BACKLOG_SPACE", "BACKLOG_API_KEY",
    "JIRA_BASE_URL", "JIRA_EMAIL", "JIRA_API_TOKEN", "JIRA_STORY_POINTS_FIELD",
]


def resolve_env(environ=None, dotenv_path=".env") -> dict[str, str]:
    """Machine environment wins; missing or empty values fall back to .env."""
    machine = os.environ if environ is None else environ
    file_vals = {}
    if Path(dotenv_path).exists():
        try:
            file_vals = dotenv_values(dotenv_path) or {}
        except OSError:
            file_vals = {}
    out = {}
    for key in ENV_KEYS:
        value = machine.get(key)
        if value is None or value == "":
            value = file_vals.get(key)
        if value is not None:
            out[key] = value
    return out

SOURCE_KEYS = {
    "azure": ("repos", "azure_repos"),
    "github": ("repos", "github_repos"),
    "jira": ("projects", "jira_projects"),
}


def load_teams(path="teams.yml") -> dict[str, dict]:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)["teams"]


def list_teams(path="teams.yml") -> list[str]:
    return list(load_teams(path))


_TICKET_MONTH_RE = re.compile(r"^tickets-(\d{4}-\d{2})\.csv$")


def available_months(team: str, teams_dir="teams") -> list[str]:
    """Months (YYYY-MM) for which the team has a tickets-YYYY-MM.csv file."""
    directory = Path(teams_dir) / team
    if not directory.is_dir():
        return []
    months = set()
    for path in directory.iterdir():
        if not path.is_file():
            continue
        match = _TICKET_MONTH_RE.match(path.name)
        if match:
            months.add(match.group(1))
    return sorted(months)


def team_sources(team_cfg: dict) -> dict:
    out = {}
    for kind, (field, out_key) in SOURCE_KEYS.items():
        section = team_cfg.get(kind)
        raw = (section or {}).get(field)
        values = sorted(raw or [])
        if kind in ("azure", "github") and raw is None:
            values = ["*"]  # default: all repos in AZURE_PROJECT / GITHUB_ORG
        out[out_key] = values
    return out


def unique_sources(teams: dict) -> dict:
    out = {out_key: set() for _, out_key in SOURCE_KEYS.values()}
    for team_cfg in teams.values():
        for out_key, values in team_sources(team_cfg).items():
            out[out_key].update(values)
    return {k: sorted(v) for k, v in out.items()}


def team_size(team_cfg: dict) -> int:
    return len(team_cfg.get("members") or [])


def load_ticket_keys(team: str, year_month: str, teams_dir="teams") -> set[str]:
    path = Path(teams_dir) / team / f"tickets-{year_month}.csv"
    keys = set()
    with open(path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            key = (row.get("key") or "").strip().upper()
            if key:
                keys.add(key)
    return keys


def ticket_keys_by_month(team: str, months: list[str], teams_dir="teams") -> dict[str, set[str]]:
    """Monthly ticket lists for a team; a missing month file means no keys that month."""
    out = {}
    for ym in months:
        try:
            out[ym] = load_ticket_keys(team, ym, teams_dir=teams_dir)
        except FileNotFoundError:
            out[ym] = set()
    return out


def months_between(start: dt.date, end: dt.date) -> list[str]:
    months = []
    y, m = start.year, start.month
    while (y, m) <= (end.year, end.month):
        months.append(f"{y:04d}-{m:02d}")
        m += 1
        if m > 12:
            y, m = y + 1, 1
    return months


def _shift_month(year_month: str, delta: int) -> str:
    y, m = map(int, year_month.split("-"))
    total = y * 12 + (m - 1) + delta
    return f"{total // 12:04d}-{total % 12 + 1:02d}"


def previous_month(year_month: str) -> str:
    return _shift_month(year_month, -1)


def months_window(end_month: str, count: int) -> list[str]:
    """`count` months ending at `end_month`, oldest first."""
    return [_shift_month(end_month, -i) for i in range(count - 1, -1, -1)]
