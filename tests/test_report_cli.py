import os
import subprocess
import sys
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]


def test_report_cli_writes_csv_html_and_excel(tmp_path):
    env = os.environ | {
        "DATA_DIR": str(ROOT / "tests/fixtures/raw"),
        "TEAMS_PATH": str(ROOT / "tests/fixtures/teams.yml"),
        "TEAMS_DIR": str(ROOT / "tests/fixtures/teams"),
        "PROCESSED_DIR": str(tmp_path / "processed"),
        "REPORTS_DIR": str(tmp_path / "reports"),
    }
    r = subprocess.run(
        [sys.executable, str(ROOT / "report.py"), "--team", "team-a", "--month", "2026-01"],
        env=env, capture_output=True, text=True, encoding="utf-8",
    )
    assert r.returncode == 0, r.stderr
    processed = tmp_path / "processed"
    for name in ("tickets.csv", "prs.csv", "pr_comments_classified.csv", "ticket_comments_classified.csv"):
        assert (processed / name).exists()
    report_html = tmp_path / "reports" / "team-a-2026-01.html"
    assert report_html.exists()
    text = report_html.read_text(encoding="utf-8")
    assert "<svg" in text and "team-a" in text
    assert "team-a" in r.stdout and str(report_html) in r.stdout
    report_xlsx = tmp_path / "reports" / "team-a-2026-01.xlsx"
    assert report_xlsx.exists()
    assert str(report_xlsx) in r.stdout
    assert len(load_workbook(report_xlsx).sheetnames) == 6


def test_report_cli_range_and_default_period(tmp_path):
    import shutil

    teams_dir = tmp_path / "teams"
    shutil.copytree(ROOT / "tests/fixtures/teams", teams_dir)
    (teams_dir / "team-a" / "tickets-2026-02.csv").write_text("key\nJ-2\n", encoding="utf-8")
    base_env = os.environ | {
        "DATA_DIR": str(ROOT / "tests/fixtures/raw"),
        "TEAMS_PATH": str(ROOT / "tests/fixtures/teams.yml"),
        "TEAMS_DIR": str(teams_dir),
        "PROCESSED_DIR": str(tmp_path / "processed"),
    }

    def run(reports_name, *args):
        env = base_env | {"REPORTS_DIR": str(tmp_path / reports_name)}
        return subprocess.run(
            [sys.executable, str(ROOT / "report.py"), "--team", "team-a", *args],
            env=env, capture_output=True, text=True, encoding="utf-8",
        )

    r = run("reports_range", "--from-month", "2026-01", "--to-month", "2026-02")
    assert r.returncode == 0, r.stderr
    assert "Kỳ: 2026-01 – 2026-02" in r.stdout
    for ext in ("html", "xlsx"):
        assert (tmp_path / "reports_range" / f"team-a-2026-01_2026-02.{ext}").exists()

    r = run("reports_default")
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "reports_default" / "team-a-2026-01_2026-02.html").exists()
    assert (tmp_path / "reports_default" / "team-a-2026-01_2026-02.xlsx").exists()

    r = run("reports_from", "--from-month", "2026-02")
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "reports_from" / "team-a-2026-02.html").exists()
    assert (tmp_path / "reports_from" / "team-a-2026-02.xlsx").exists()

    r = run("reports_to", "--to-month", "2026-01")
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "reports_to" / "team-a-2026-01.html").exists()
    assert (tmp_path / "reports_to" / "team-a-2026-01.xlsx").exists()


def test_report_cli_rejects_bad_period_flags(tmp_path):
    env = os.environ | {
        "DATA_DIR": str(ROOT / "tests/fixtures/raw"),
        "TEAMS_PATH": str(ROOT / "tests/fixtures/teams.yml"),
        "TEAMS_DIR": str(ROOT / "tests/fixtures/teams"),
        "PROCESSED_DIR": str(tmp_path / "processed"),
        "REPORTS_DIR": str(tmp_path / "reports"),
    }
    cases = [
        ["--month", "2026-01", "--from-month", "2026-01"],
        ["--from-month", "2026-03", "--to-month", "2026-01"],
        ["--from-month", "2026-13"],
    ]
    for args in cases:
        r = subprocess.run(
            [sys.executable, str(ROOT / "report.py"), "--team", "team-a", *args],
            env=env, capture_output=True, text=True, encoding="utf-8",
        )
        assert r.returncode != 0, args


def test_report_cli_partial_bounds_without_csv_months(tmp_path):
    empty_teams = tmp_path / "teams"
    empty_teams.mkdir()
    base_env = os.environ | {
        "DATA_DIR": str(ROOT / "tests/fixtures/raw"),
        "TEAMS_PATH": str(ROOT / "tests/fixtures/teams.yml"),
        "TEAMS_DIR": str(empty_teams),
        "PROCESSED_DIR": str(tmp_path / "processed"),
    }

    env = base_env | {"REPORTS_DIR": str(tmp_path / "to_only")}
    r = subprocess.run(
        [sys.executable, str(ROOT / "report.py"), "--team", "team-a", "--to-month", "2026-01"],
        env=env, capture_output=True, text=True, encoding="utf-8",
    )
    assert r.returncode == 0, r.stderr
    assert "Tháng: 2026-01" in r.stdout
    assert (tmp_path / "to_only" / "team-a-2026-01.html").exists()
    assert (tmp_path / "to_only" / "team-a-2026-01.xlsx").exists()

    env = base_env | {"REPORTS_DIR": str(tmp_path / "from_only")}
    r = subprocess.run(
        [sys.executable, str(ROOT / "report.py"), "--team", "team-a", "--from-month", "2026-02"],
        env=env, capture_output=True, text=True, encoding="utf-8",
    )
    assert r.returncode == 0, r.stderr
    assert "Tháng: 2026-02" in r.stdout
    assert (tmp_path / "from_only" / "team-a-2026-02.html").exists()
