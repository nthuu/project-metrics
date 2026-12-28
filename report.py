import argparse
import datetime as dt
import os
import sys

from metrics.config import available_months, list_teams
from metrics.excel_report import write_excel_report
from metrics.html_report import write_html_report
from metrics.report import build_team_report, write_processed_csvs


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Build team report: processed CSVs + self-contained HTML + Excel")
    parser.add_argument("--team", default=os.getenv("TEAM") or None)
    parser.add_argument("--month", default=os.getenv("MONTH") or None)
    parser.add_argument("--from-month", default=os.getenv("FROM_MONTH") or None)
    parser.add_argument("--to-month", default=os.getenv("TO_MONTH") or None)
    parser.add_argument("--data-dir", default=os.getenv("DATA_DIR", "data/raw"))
    parser.add_argument("--teams", default=os.getenv("TEAMS_PATH", "teams.yml"))
    parser.add_argument("--teams-dir", default=os.getenv("TEAMS_DIR", "teams"))
    parser.add_argument("--processed-dir", default=os.getenv("PROCESSED_DIR", "data/processed"))
    parser.add_argument("--reports-dir", default=os.getenv("REPORTS_DIR", "reports"))
    args = parser.parse_args(argv)

    if args.month and (args.from_month or args.to_month):
        parser.error("--month cannot be combined with --from-month/--to-month")

    team = args.team or list_teams(args.teams)[0]
    if args.month:
        from_month, to_month = args.month, None
    else:
        months = available_months(team, args.teams_dir)
        fallback = dt.date.today().strftime("%Y-%m")
        from_month = args.from_month or (months[0] if months else (args.to_month or fallback))
        to_month = args.to_month or (months[-1] if months else from_month)
    try:
        report = build_team_report(
            team, from_month, to_month, data_dir=args.data_dir,
            teams_path=args.teams, teams_dir=args.teams_dir,
        )
    except ValueError as exc:
        parser.error(str(exc))
    paths = write_processed_csvs(report, args.processed_dir)
    html_path = write_html_report(report, args.reports_dir)
    excel_path = write_excel_report(report, args.reports_dir)

    cur = report["current"]
    if report["from_month"] == report["to_month"]:
        period_line = f"Tháng: {report['from_month']}"
    else:
        period_line = f"Kỳ: {report['from_month']} – {report['to_month']}"
    print(f"Team: {team} — {period_line}")
    print(f"Hoàn thành ticket: {cur['tickets']['completion_rate']} — "
          f"blocker/major: {cur['comments']['blocker_major_ratio']} — "
          f"chưa phân loại: {cur['comments']['unclassified_ratio']}")
    for line in report["retro"]:
        print(f"- {line}")
    print("CSV: " + ", ".join(str(p) for p in paths.values()))
    print(f"HTML: {html_path}")
    print(f"Excel: {excel_path}")


if __name__ == "__main__":
    main()
