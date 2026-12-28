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
