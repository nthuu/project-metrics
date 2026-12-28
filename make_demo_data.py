import argparse
import csv
import datetime as dt
import json
import random
from pathlib import Path

from metrics.config import months_window

MEMBER_COUNTS = [3, 6, 4, 5]

# Pool phủ đủ 7 nhãn; câu cuối cố tình không khớp keyword nào -> unclassified.
COMMENT_POOL = [
    "must fix before merge",
    "この部分は必須です",
    "バグがあります",
    "bug: wrong result",
    "minor suggestion: rename",
    "軽微な改善提案です",
    "nit: typo here",
    "誤字があります",
    "Why this change?",
    "なぜこの実装にしましたか",
    "LGTM",
    "ありがとうございます",
    "Please take a look when you have time",
    "調査結果を共有します",
    "見積を更新しました",
    "Design doc is ready",
    "実装しました",
    "test passed",
    "ready for release",
    "minor: update the design doc",
]

INJECTION_BODY = "<script>alert(1)</script>"
FORMULA_BODY = "=cmd() please check"


def _month_start(ym: str) -> dt.datetime:
    y, m = map(int, ym.split("-"))
    return dt.datetime(y, m, 1, tzinfo=dt.timezone.utc)


def _iso(d: dt.datetime) -> str:
    return d.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _next_month(start: dt.datetime) -> dt.datetime:
    if start.month == 12:
        return start.replace(year=start.year + 1, month=1)
    return start.replace(month=start.month + 1)


def generate_demo_data(
    out_dir,
    teams: int = 2,
    months: int = 6,
    seed: int = 42,
    end_month: str | None = None,
) -> dict:
    rng = random.Random(seed)
    end_month = end_month or dt.date.today().strftime("%Y-%m")
    month_list = months_window(end_month, months)
    out = Path(out_dir)
    raw_dir = out / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    team_names = [f"team-{i}" for i in range(1, teams + 1)]
    team_meta = {}
    all_prs, all_pr_comments, all_tickets, all_ticket_comments = [], [], [], []
    csv_rows: dict[tuple[str, str], list[str]] = {}

    for ti, team in enumerate(team_names, start=1):
        size = MEMBER_COUNTS[(ti - 1) % len(MEMBER_COUNTS)]
        members = [f"member-{j}" for j in range(1, size + 1)]
        gh_repo = f"demo-org/team-{ti}-repo"
        az_repo = f"team-{ti}-repo"
        jira_proj = f"T{ti}"
        backlog_proj = f"B{ti}"
        team_meta[team] = {
            "members": members,
            "github_repo": gh_repo,
            "azure_repo": az_repo,
            "jira_proj": jira_proj,
            "backlog_proj": backlog_proj,
        }
        seq = 0
        pr_num = {"github": 0, "azure": 0}
        added_outside = False
        added_stuck = False

        for month_idx, ym in enumerate(month_list):
            start = _month_start(ym)
            end = _next_month(start)
            n_tickets = 4 + (1 if rng.random() < 0.4 else 0)
            open_count = 1 if n_tickets == 4 else 2

            month_keys = []
            for idx in range(n_tickets):
                seq += 1
                use_jira = idx % 2 == 0
                proj = jira_proj if use_jira else backlog_proj
                key = f"{proj}-{seq}"
                month_keys.append(key)
                done = idx < n_tickets - open_count
                created = start + dt.timedelta(days=rng.randint(0, 3), hours=rng.randint(0, 23))
                closed = created + dt.timedelta(days=rng.randint(2, 9)) if done else None
                if idx == 0 and rng.random() < 0.25:
                    issue_type = "Epic"
                elif idx == 1 and rng.random() < 0.25:
                    issue_type = "Sub-task"
                else:
                    issue_type = rng.choice(["Story", "Bug", "Task"])
                points = None if rng.random() < 0.15 else rng.randint(1, 8)
                if use_jira:
                    status = "Done" if done else rng.choice(["In Progress", "To Do"])
                else:
                    status = rng.choice(["Resolved", "Closed"]) if done else rng.choice(["Open", "In Progress"])
                record = {
                    "source": "jira" if use_jira else "backlog",
                    "key": key,
                    "project": proj,
                    "title": f"{key} demo work item",
                    "status": status,
                    "status_category": "done" if done else "open",
                    "type": issue_type,
                    "priority": rng.choice(["High", "Medium", "Low"]),
                    "points": points,
                    "created": _iso(created),
                    "updated": _iso(closed or created + dt.timedelta(days=1)),
                    "closed": _iso(closed) if closed else None,
                    "assignee": rng.choice(members),
                    "reporter": rng.choice(members),
                    "labels": [],
                }
                all_tickets.append(record)
                for _ in range(rng.randint(0, 2)):
                    all_ticket_comments.append({
                        "source": record["source"],
                        "ticket_key": key,
                        "author": rng.choice(members),
                        "created": _iso(min(created + dt.timedelta(hours=rng.randint(2, 30)),
                                            end - dt.timedelta(hours=1))),
                        "body": rng.choice(COMMENT_POOL),
                    })

            if not added_stuck:
                added_stuck = True
                seq += 1
                key = f"{jira_proj}-{seq}"
                month_keys.append(key)
                created = start - dt.timedelta(days=45)
                all_tickets.append({
                    "source": "jira", "key": key, "project": jira_proj,
                    "title": f"{key} long running item", "status": "In Progress",
                    "status_category": "open", "type": "Story", "priority": "High",
                    "points": 5, "created": _iso(created),
                    "updated": _iso(start + dt.timedelta(days=1)), "closed": None,
                    "assignee": rng.choice(members), "reporter": rng.choice(members),
                    "labels": [],
                })
            csv_rows[(team, ym)] = month_keys

            if not added_outside:
                added_outside = True
                all_tickets.append({
                    "source": "jira", "key": f"{jira_proj}-900", "project": jira_proj,
                    "title": "ticket ngoai danh sach thang", "status": "Open",
                    "status_category": "open", "type": "Story", "priority": "Low",
                    "points": 1, "created": _iso(start + dt.timedelta(days=2)),
                    "updated": _iso(start + dt.timedelta(days=2)), "closed": None,
                    "assignee": rng.choice(members), "reporter": rng.choice(members),
                    "labels": [],
                })

            comment_queue = list(COMMENT_POOL)
            rng.shuffle(comment_queue)

            def next_body() -> str:
                return comment_queue.pop(0) if comment_queue else rng.choice(COMMENT_POOL)

            n_prs = rng.randint(2, 4)
            first_body = None
            for p in range(n_prs):
                source = "github" if p % 2 == 0 else "azure"
                pr_num[source] += 1
                repo = gh_repo if source == "github" else az_repo
                if p == 1 and len(month_keys) >= 2:
                    title = f"Implement {month_keys[0]} {month_keys[1]}"
                    branch = f"{month_keys[0].lower()}-{month_keys[1].lower()}"
                elif p == 2:
                    title = "Chore update dependencies"
                    branch = "chore/deps"
                else:
                    key = month_keys[p % len(month_keys)]
                    title = f"Implement {key}"
                    branch = f"{key.lower()}-work" if p % 2 else f"{key}-work"
                created = start + dt.timedelta(days=rng.randint(2, 19), hours=rng.randint(0, 23))
                is_closed = rng.random() < 0.7
                merged = created + dt.timedelta(hours=rng.randint(1, 48)) if is_closed else None
                reviewers = rng.sample(members, rng.randint(0, min(2, len(members))))
                if source == "github":
                    files_changed = rng.randint(1, 12)
                    additions = rng.randint(5, 300)
                    deletions = rng.randint(0, 200)
                    commits_count = rng.randint(1, 8)
                else:
                    files_changed = additions = deletions = commits_count = None
                pr = {
                    "source": source, "repo": repo, "number": pr_num[source],
                    "title": title, "description": f"Demo PR for {team}",
                    "branch": branch, "author": rng.choice(members),
                    "state": "closed" if is_closed else "open",
                    "created": _iso(created),
                    "merged_at": _iso(merged) if merged else None,
                    "closed_at": _iso(merged) if merged else None,
                    "reviewers": reviewers, "files_changed": files_changed,
                    "additions": additions, "deletions": deletions,
                    "commits_count": commits_count,
                }
                all_prs.append(pr)

                def add_pr_comment(author, kind, when, body, file_path=None):
                    all_pr_comments.append({
                        "source": source, "repo": repo, "pr_number": pr["number"],
                        "kind": kind, "author": author, "created": _iso(when),
                        "file_path": file_path if kind == "review_comment" else None,
                        "body": body,
                    })

                for ci in range(rng.randint(1, 4)):
                    if ci == 0 and first_body is not None:
                        body = first_body
                    else:
                        body = next_body()
                        if first_body is None:
                            first_body = body
                    when = min(created + dt.timedelta(hours=rng.randint(1, 30)),
                               end - dt.timedelta(hours=1))
                    add_pr_comment(rng.choice(members), "review_comment", when,
                                   body, "src/demo.py")
                if p == 0 and source == "github":
                    add_pr_comment("dependabot[bot]", "review_comment",
                                   created + dt.timedelta(hours=1), "bug: bumped dependency",
                                   "package.json")
                    add_pr_comment(rng.choice(members), "review_summary",
                                   created + dt.timedelta(hours=2), "")
                    add_pr_comment(rng.choice(members), "review_comment",
                                   created + dt.timedelta(hours=3), INJECTION_BODY, "a.py")
                    add_pr_comment(rng.choice(members), "issue_comment",
                                   created + dt.timedelta(hours=4), FORMULA_BODY)

    teams_lines = ["teams:"]
    for team in team_names:
        meta = team_meta[team]
        teams_lines.append(f"  {team}:")
        teams_lines.append("    members:")
        for m in meta["members"]:
            teams_lines.append(
                f"      - {{name: {m}, github: {m}, azure: {m}@demo, "
                f"backlog: {m}, jira: {m}@demo}}"
            )
        teams_lines.append(f"    azure:\n      repos: [{meta['azure_repo']}]")
        teams_lines.append(f"    github:\n      repos: [{meta['github_repo']}]")
        teams_lines.append(f"    jira:\n      projects: [{meta['jira_proj']}]")
    (out / "teams.yml").write_text("\n".join(teams_lines) + "\n", encoding="utf-8")

    for (team, ym), keys in csv_rows.items():
        tdir = out / "teams" / team
        tdir.mkdir(parents=True, exist_ok=True)
        with open(tdir / f"tickets-{ym}.csv", "w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["key"])
            for key in keys:
                writer.writerow([key])

    def write_json(name: str, payload: dict) -> None:
        (raw_dir / name).write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    write_json("github.json", {
        "prs": [p for p in all_prs if p["source"] == "github"],
        "pr_comments": [c for c in all_pr_comments if c["source"] == "github"],
    })
    write_json("azure.json", {
        "prs": [p for p in all_prs if p["source"] == "azure"],
        "pr_comments": [c for c in all_pr_comments if c["source"] == "azure"],
    })
    write_json("jira.json", {
        "tickets": [t for t in all_tickets if t["source"] == "jira"],
        "ticket_comments": [c for c in all_ticket_comments if c["source"] == "jira"],
    })
    write_json("backlog.json", {
        "tickets": [t for t in all_tickets if t["source"] == "backlog"],
        "ticket_comments": [c for c in all_ticket_comments if c["source"] == "backlog"],
    })
    return {"teams": team_names, "months": month_list}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Generate deterministic demo data")
    parser.add_argument("--out", default="demo")
    parser.add_argument("--teams", type=int, default=2)
    parser.add_argument("--months", type=int, default=6)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--end-month", default=None)
    args = parser.parse_args(argv)
    info = generate_demo_data(args.out, teams=args.teams, months=args.months,
                              seed=args.seed, end_month=args.end_month)
    print(f"Generated demo data in {args.out}: teams={info['teams']} months={info['months']}")


if __name__ == "__main__":
    main()
