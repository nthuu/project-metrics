import datetime as dt

from metrics.config import load_teams, load_ticket_keys, months_between, team_size, unique_sources


def test_load_teams_and_unique_sources(tmp_path):
    (tmp_path / "teams.yml").write_text(
        "teams:\n"
        "  a:\n"
        "    members: [{name: x}, {name: y}]\n"
        "    azure: {repos: [r1]}\n"
        "    github: {repos: [o/r1]}\n"
        "    backlog: {projects: [P]}\n"
        "    jira: {projects: [J]}\n"
        "  b:\n"
        "    members: [{name: z}]\n"
        "    azure: {repos: [r1, r2]}\n"
        "    github: {repos: [o/r1]}\n"
        "    backlog: {projects: [P, Q]}\n"
        "    jira: {projects: [J]}\n",
        encoding="utf-8",
    )
    teams = load_teams(tmp_path / "teams.yml")
    assert team_size(teams["a"]) == 2
    assert unique_sources(teams) == {
        "azure_repos": ["r1", "r2"],
        "github_repos": ["o/r1"],
        "backlog_projects": ["P", "Q"],
        "jira_projects": ["J"],
    }


def test_load_ticket_keys_from_csv(tmp_path):
    d = tmp_path / "teams" / "a"
    d.mkdir(parents=True)
    (d / "tickets-2026-01.csv").write_text("key\nproj-12\n\nABC-5\n", encoding="utf-8")
    assert load_ticket_keys("a", "2026-01", teams_dir=tmp_path / "teams") == {"PROJ-12", "ABC-5"}


def test_months_between():
    assert months_between(dt.date(2025, 11, 15), dt.date(2026, 2, 3)) == [
        "2025-11", "2025-12", "2026-01", "2026-02",
    ]
