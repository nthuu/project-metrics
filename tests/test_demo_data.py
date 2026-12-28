from openpyxl import load_workbook

from metrics.classify import LABELS
from metrics.config import load_teams, team_size
from metrics.excel_report import write_excel_report
from metrics.html_report import write_html_report
from metrics.report import build_team_report, write_processed_csvs


def test_demo_data_deterministic(tmp_path):
    from make_demo_data import generate_demo_data

    info1 = generate_demo_data(tmp_path / "a", teams=2, months=3, seed=7, end_month="2026-03")
    info2 = generate_demo_data(tmp_path / "b", teams=2, months=3, seed=7, end_month="2026-03")
    assert info1 == info2 == {
        "teams": ["team-1", "team-2"],
        "months": ["2026-01", "2026-02", "2026-03"],
    }
    for name in ("github.json", "jira.json", "azure.json", "backlog.json"):
        assert (tmp_path / "a" / "raw" / name).read_text(encoding="utf-8") == \
            (tmp_path / "b" / "raw" / name).read_text(encoding="utf-8")


def test_demo_data_runs_full_pipeline(tmp_path):
    from make_demo_data import generate_demo_data

    out = tmp_path / "demo"
    info = generate_demo_data(out, teams=2, months=3, seed=7, end_month="2026-03")
    teams = load_teams(out / "teams.yml")
    assert len(teams) == 2
    assert team_size(teams["team-1"]) != team_size(teams["team-2"])
    assert "<script>" in (out / "raw" / "github.json").read_text(encoding="utf-8")

    seen_labels = set()
    seen_phases = set()
    for team in info["teams"]:
        for ym in info["months"]:
            rep = build_team_report(
                team, ym, data_dir=out / "raw",
                teams_path=out / "teams.yml", teams_dir=out / "teams",
            )
            seen_labels |= {k for k, v in rep["current"]["comments"]["counts"].items() if v > 0}
            for key in ("pr_comments", "ticket_comments"):
                seen_phases |= set(rep["frames"][key]["phase"].dropna())
            assert rep["current"]["tickets"]["in_list"] > 0
            assert rep["repeated"]["group_count"] >= 1
            write_processed_csvs(rep, tmp_path / "processed" / team / ym)
            html_path = write_html_report(
                rep, tmp_path / "reports" / team, filename=f"{team}-{ym}.html",
            )
            assert html_path.exists()
            text = html_path.read_text(encoding="utf-8")
            assert "http://" not in text
            assert "<script>alert(1)</script>" not in text
            excel_path = write_excel_report(rep, tmp_path / "reports" / team)
            assert excel_path.exists()
            assert len(load_workbook(excel_path).sheetnames) == 6

    assert seen_labels == set(LABELS)  # đủ 7 nhãn kể cả unclassified
    assert "unknown" in seen_phases
    assert len(seen_phases - {"unknown"}) >= 2
