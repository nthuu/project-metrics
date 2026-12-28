import datetime as dt

from metrics.config import (
    load_teams, load_ticket_keys, months_between, months_window, previous_month,
    team_size, team_sources, ticket_keys_by_month, unique_sources,
)


def test_load_teams_and_unique_sources(tmp_path):
    (tmp_path / "teams.yml").write_text(
        "teams:\n"
        "  a:\n"
        "    members: [{name: x}, {name: y}]\n"
        "    azure: {repos: [r1]}\n"
        "    github: {repos: [o/r1]}\n"
        "    jira: {projects: [J]}\n"
        "  b:\n"
        "    members: [{name: z}]\n"
        "    azure: {repos: [r1, r2]}\n"
        "    github: {repos: [o/r1]}\n"
        "    jira: {projects: [J]}\n",
        encoding="utf-8",
    )
    teams = load_teams(tmp_path / "teams.yml")
    assert team_size(teams["a"]) == 2
    assert unique_sources(teams) == {
        "azure_repos": ["r1", "r2"],
        "github_repos": ["o/r1"],
        "jira_projects": ["J"],
    }


def test_team_sources_azure_defaults_to_all_repos(tmp_path):
    (tmp_path / "teams.yml").write_text(
        "teams:\n"
        "  a:\n"
        "    members: [{name: x}]\n"
        "    azure: {}\n"
        "  b:\n"
        "    members: [{name: y}]\n",
        encoding="utf-8",
    )
    teams = load_teams(tmp_path / "teams.yml")
    assert team_sources(teams["a"])["azure_repos"] == ["*"]
    assert team_sources(teams["b"])["azure_repos"] == ["*"]
    assert unique_sources(teams)["azure_repos"] == ["*"]
    assert team_sources({"members": [], "azure": {"repos": []}})["azure_repos"] == []


def test_team_sources_github_defaults_to_all_org_repos(tmp_path):
    (tmp_path / "teams.yml").write_text(
        "teams:\n"
        "  a:\n"
        "    members: [{name: x}]\n"
        "  b:\n"
        "    members: [{name: y}]\n"
        "    github: {repos: []}\n"
        "  c:\n"
        "    members: [{name: z}]\n"
        "    github: {repos: [o/r]}\n",
        encoding="utf-8",
    )
    teams = load_teams(tmp_path / "teams.yml")
    assert team_sources(teams["a"])["github_repos"] == ["*"]
    assert team_sources(teams["b"])["github_repos"] == []
    assert team_sources(teams["c"])["github_repos"] == ["o/r"]
    assert unique_sources(teams)["github_repos"] == ["*", "o/r"]


def test_load_ticket_keys_from_csv(tmp_path):
    d = tmp_path / "teams" / "a"
    d.mkdir(parents=True)
    (d / "tickets-2026-01.csv").write_text("key\nproj-12\n\nABC-5\n", encoding="utf-8")
    assert load_ticket_keys("a", "2026-01", teams_dir=tmp_path / "teams") == {"PROJ-12", "ABC-5"}


def test_months_between():
    assert months_between(dt.date(2025, 11, 15), dt.date(2026, 2, 3)) == [
        "2025-11", "2025-12", "2026-01", "2026-02",
    ]


def test_team_scope_helpers(tmp_path):
    from metrics.config import (
        list_teams, months_window, previous_month, team_sources,
        ticket_keys_by_month, unique_sources as us,
    )

    p = tmp_path / "teams.yml"
    p.write_text(
        "teams:\n"
        "  a:\n"
        "    members: [{name: x}]\n"
        "    azure: {repos: [r1]}\n"
        "    github: {repos: [o/r]}\n"
        "    jira: {projects: [J]}\n",
        encoding="utf-8",
    )
    assert list_teams(p) == ["a"]
    teams = load_teams(p)
    assert team_sources(teams["a"]) == {
        "azure_repos": ["r1"], "github_repos": ["o/r"],
        "jira_projects": ["J"],
    }
    assert us(teams)["jira_projects"] == ["J"]


def test_ticket_keys_by_month_missing_file_is_empty(tmp_path):
    d = tmp_path / "teams" / "a"
    d.mkdir(parents=True)
    (d / "tickets-2026-01.csv").write_text("key\nj-1\n", encoding="utf-8")
    out = ticket_keys_by_month("a", ["2025-12", "2026-01"], teams_dir=tmp_path / "teams")
    assert out == {"2025-12": set(), "2026-01": {"J-1"}}


def test_month_math():
    assert previous_month("2026-01") == "2025-12"
    assert months_window("2026-02", 3) == ["2025-12", "2026-01", "2026-02"]


def test_resolve_env_prefers_machine_env_then_dotenv(tmp_path):
    from metrics.config import resolve_env

    dotenv = tmp_path / ".env"
    dotenv.write_text(
        "GITHUB_TOKEN=file-token\n"
        "AZURE_PAT=file-pat\n"
        "BACKLOG_API_KEY=file-key\n"
        "JIRA_BASE_URL=https://jira.example\n",
        encoding="utf-8",
    )
    env = resolve_env(
        environ={"GITHUB_TOKEN": "machine-token", "AZURE_PAT": ""},
        dotenv_path=dotenv,
    )
    assert env["GITHUB_TOKEN"] == "machine-token"   # machine env wins
    assert env["AZURE_PAT"] == "file-pat"           # empty machine value -> .env
    assert env["BACKLOG_API_KEY"] == "file-key"     # missing -> .env
    assert env["JIRA_BASE_URL"] == "https://jira.example"
    assert "AZURE_ORG" not in env


def test_available_months_scans_ticket_csv_files(tmp_path):
    from metrics.config import available_months

    tdir = tmp_path / "teams" / "t"
    tdir.mkdir(parents=True)
    (tdir / "tickets-2026-02.csv").write_text("key\n", encoding="utf-8")
    (tdir / "tickets-2026-01.csv").write_text("key\n", encoding="utf-8")
    (tdir / "notes.txt").write_text("x", encoding="utf-8")
    (tdir / "tickets-2026-1.csv").write_text("key\n", encoding="utf-8")
    assert available_months("t", tmp_path / "teams") == ["2026-01", "2026-02"]


def test_available_months_missing_team_returns_empty(tmp_path):
    from metrics.config import available_months

    assert available_months("nope", tmp_path / "teams") == []
