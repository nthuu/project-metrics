import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_notebook_executes_on_fixtures(tmp_path):
    env = os.environ | {
        "TEAM": "team-a",
        "MONTH": "2026-01",
        "DATA_DIR": str(ROOT / "tests/fixtures/raw"),
        "TEAMS_PATH": str(ROOT / "tests/fixtures/teams.yml"),
        "TEAMS_DIR": str(ROOT / "tests/fixtures/teams"),
        "PROCESSED_DIR": str(tmp_path / "processed"),
        "REPORTS_DIR": str(tmp_path / "reports"),
    }
    out = tmp_path / "out.ipynb"
    r = subprocess.run(
        [sys.executable, "-m", "jupyter", "nbconvert", "--to", "notebook",
         "--execute", str(ROOT / "analysis.ipynb"),
         "--output-dir", str(tmp_path), "--output", "out.ipynb"],
        env=env, capture_output=True, text=True,
    )
    assert r.returncode == 0, r.stderr
    assert out.exists()
    processed = tmp_path / "processed"
    for name in ("tickets.csv", "prs.csv", "pr_comments_classified.csv", "ticket_comments_classified.csv"):
        assert (processed / name).exists()
    report_html = tmp_path / "reports" / "team-a-2026-01.html"
    assert report_html.exists()
    text = report_html.read_text(encoding="utf-8")
    assert "<svg" in text and "team-a" in text
