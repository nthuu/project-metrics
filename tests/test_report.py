import json

import pandas as pd

from metrics.report import build_team_report, write_processed_csvs


def _ylist(xs):
    return "[" + ", ".join(f'"{x}"' for x in xs) + "]"


def _setup(
    tmp_path,
    *,
    members=1,
    azure_repos=(),
    github_repos=("o/r",),
    jira_projects=("J",),
    months=None,
    github=None,
    jira=None,
    azure=None,
    backlog=None,
):
    member_lines = "\n".join(f"      - {{name: m{i}}}" for i in range(members))
    (tmp_path / "teams.yml").write_text(
        "teams:\n"
        "  t:\n"
        "    members:\n"
        f"{member_lines}\n"
        f"    azure: {{repos: {_ylist(list(azure_repos))}}}\n"
        f"    github: {{repos: {_ylist(list(github_repos))}}}\n"
        f"    jira: {{projects: {_ylist(list(jira_projects))}}}\n",
        encoding="utf-8",
    )
    tdir = tmp_path / "teams" / "t"
    tdir.mkdir(parents=True)
    for ym, keys in (months or {}).items():
        (tdir / f"tickets-{ym}.csv").write_text(
            "key\n" + "".join(f"{k}\n" for k in keys), encoding="utf-8",
        )
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "github.json").write_text(
        json.dumps(github or {"prs": [], "pr_comments": []}), encoding="utf-8",
    )
    (raw / "jira.json").write_text(
        json.dumps(jira or {"tickets": [], "ticket_comments": []}), encoding="utf-8",
    )
    if azure is not None:
        (raw / "azure.json").write_text(json.dumps(azure), encoding="utf-8")
    if backlog is not None:
        (raw / "backlog.json").write_text(json.dumps(backlog), encoding="utf-8")
    return {
        "data_dir": raw,
        "teams_path": tmp_path / "teams.yml",
        "teams_dir": tmp_path / "teams",
    }


def _report(tmp_path, month="2026-01", prev_months=5, to_month=None, **setup_kw):
    paths = _setup(tmp_path, **setup_kw)
    return build_team_report("t", month, to_month, **paths, prev_months=prev_months)


def test_report_metrics_end_to_end(tmp_path):
    pr1 = {
        "source": "github", "repo": "o/r", "number": 1, "title": "J-1 fix",
        "description": "", "branch": "j-1", "author": "alice", "state": "closed",
        "created": "2026-01-02T00:00:00Z", "merged_at": "2026-01-02T12:00:00Z",
        "closed_at": "2026-01-02T12:00:00Z", "reviewers": [],
        "files_changed": 2, "additions": 10, "deletions": 20, "commits_count": 1,
    }
    pr2 = {
        **pr1, "number": 2, "title": "chore", "branch": "chore",
        "created": "2026-01-05T00:00:00Z", "merged_at": None, "closed_at": None,
        "files_changed": 1, "additions": 30, "deletions": 40,
    }
    github = {
        "prs": [pr1, pr2],
        "pr_comments": [
            {"source": "github", "repo": "o/r", "pr_number": 1, "kind": "review_comment",
             "author": "bob", "created": "2026-01-02T02:00:00Z", "file_path": "a.py",
             "body": "must fix"},
            {"source": "github", "repo": "o/r", "pr_number": 1, "kind": "review_comment",
             "author": "dependabot[bot]", "created": "2026-01-02T00:30:00Z",
             "file_path": "a.py", "body": "bug"},
        ],
    }
    jira = {
        "tickets": [{
            "source": "jira", "key": "J-1", "project": "J", "title": "s",
            "status": "Done", "status_category": "done", "type": "Story",
            "priority": "High", "points": 3, "created": "2026-01-01T00:00:00Z",
            "updated": "2026-01-03T00:00:00Z", "closed": "2026-01-03T00:00:00Z",
            "assignee": "Alice", "reporter": "Bob", "labels": [],
        }],
        "ticket_comments": [{
            "source": "jira", "ticket_key": "J-1", "author": "alice",
            "created": "2026-01-02T00:00:00Z", "body": "バグです",
        }],
    }
    rep = _report(
        tmp_path, members=2, months={"2026-01": ["J-1"]}, github=github, jira=jira,
    )
    pr, com, tic = rep["current"]["pr"], rep["current"]["comments"], rep["current"]["tickets"]

    assert pr["opened"] == 2 and pr["merged"] == 1
    assert pr["median_merge_hours"] == 12.0
    assert pr["median_first_review_hours"] == 2.0
    assert pr["median_comments_per_pr"] == 0.5
    assert pr["median_pr_size"] == 50
    assert pr["prs_with_ticket_ratio"] == 0.5
    assert pr["merged_per_member"] == 0.5

    assert com["counts"]["blocker"] == 1 and com["counts"]["major"] == 1
    assert com["total"] == 2
    assert com["blocker_major_ratio"] == 1.0 and com["unclassified_ratio"] == 0.0

    assert tic["in_list"] == 1 and tic["closed_in_month"] == 1
    assert tic["completion_rate"] == 1.0 and tic["closed_per_member"] == 0.5
    assert tic["median_lead_days"] == 2.0
    assert tic["difficulty_counts"] == {"low": 0, "medium": 1, "high": 0}
    assert tic["type_counts"] == {"Story": 1} and tic["status_counts"] == {"Done": 1}
    assert tic["tickets_with_blocker_ratio"] == 1.0
    assert tic["median_prs_per_ticket"] == 1.0
    assert tic["median_ticket_to_merge_days"] == 1.5
    assert tic["open_too_long"] == 0
    assert "diff_days" in tic["difficulty_breakdown"]

    assert rep["retro"] == []
    assert rep["examples"]["blocker"] == ["must fix"]
    frames = rep["frames"]
    assert set(frames) == {"tickets", "prs", "pr_comments", "ticket_comments"}
    assert frames["prs"]["ticket_keys"].tolist() == [["J-1"], []]
    assert "difficulty_level" in frames["tickets"].columns
    assert len(frames["pr_comments"]) == 1  # bot dropped

    paths = write_processed_csvs(rep, tmp_path / "processed")
    assert set(paths) == {"tickets", "prs", "pr_comments", "ticket_comments"}
    for path in paths.values():
        assert path.exists()
    written = pd.read_csv(paths["tickets"], dtype=str)
    assert written.loc[0, "key"] == "J-1"


def test_report_empty_month_and_bot_comment_filter(tmp_path):
    rep = _report(tmp_path, months={"2026-01": ["J-1"]})
    tic = rep["current"]["tickets"]
    assert tic["in_list"] == 1 and tic["closed_in_month"] == 0
    assert tic["completion_rate"] == 0.0
    assert tic["closed_per_member"] == 0.0
    assert tic["open_too_long"] == 0
    assert tic["difficulty_counts"] == {"low": 0, "medium": 0, "high": 0}
    assert rep["current"]["pr"]["opened"] == 0
    assert rep["current"]["comments"]["total"] == 0

    github = {
        "prs": [{
            "source": "github", "repo": "o/r", "number": 1, "title": "x",
            "branch": "x", "author": "alice", "created": "2026-01-02T00:00:00Z",
            "state": "open",
        }],
        "pr_comments": [
            {"source": "github", "repo": "o/r", "pr_number": 1, "kind": "review_comment",
             "author": "dependabot[bot]", "created": "2026-01-01T00:00:00Z", "body": "bug"},
            {"source": "github", "repo": "o/r", "pr_number": 1, "kind": "review_summary",
             "author": "bob", "created": "2026-01-02T01:00:00Z", "body": ""},
        ],
    }
    b_dir = tmp_path / "b"
    b_dir.mkdir()
    rep2 = _report(b_dir, months={"2026-01": []}, github=github)
    pr = rep2["current"]["pr"]
    assert pr["median_first_review_hours"] == 1.0
    assert pr["median_comments_per_pr"] == 1.0
    assert rep2["current"]["comments"]["total"] == 0


def test_report_excludes_epic_and_scopes_to_monthly_list(tmp_path):
    jira = {
        "tickets": [
            {"source": "jira", "key": "J-1", "project": "J", "type": "Story",
             "status": "Done", "status_category": "done", "created": "2026-01-01T00:00:00Z",
             "updated": "2026-01-02T00:00:00Z", "closed": "2026-01-02T00:00:00Z"},
            {"source": "jira", "key": "J-2", "project": "J", "type": "Epic",
             "status": "In Progress", "status_category": "open",
             "created": "2026-01-01T00:00:00Z", "updated": "2026-01-01T00:00:00Z",
             "closed": None},
            {"source": "jira", "key": "J-3", "project": "J", "type": "Story",
             "status": "Done", "status_category": "done", "created": "2025-11-01T00:00:00Z",
             "updated": "2026-01-02T00:00:00Z", "closed": "2026-01-02T00:00:00Z"},
        ],
        "ticket_comments": [
            {"source": "jira", "ticket_key": "J-1", "author": "a",
             "created": "2026-01-01T12:00:00Z", "body": "must fix"},
            {"source": "jira", "ticket_key": "J-3", "author": "a",
             "created": "2026-01-01T12:00:00Z", "body": "bug"},
        ],
    }
    rep = _report(tmp_path, months={"2026-01": ["J-1", "J-2"]}, jira=jira)
    tic = rep["current"]["tickets"]
    assert tic["in_list"] == 2
    assert sum(tic["difficulty_counts"].values()) == 1
    assert tic["open_too_long"] == 0
    com = rep["current"]["comments"]
    assert com["total"] == 1 and com["counts"]["blocker"] == 1


def test_report_azure_unknown_size_not_zero(tmp_path):
    azure = {
        "prs": [{
            "source": "azure", "repo": "r1", "number": 1, "title": "x", "branch": "x",
            "author": "alice", "state": "open", "created": "2026-01-02T00:00:00Z",
            "merged_at": None, "closed_at": None, "additions": None, "deletions": None,
        }],
        "pr_comments": [],
    }
    rep = _report(tmp_path, azure_repos=("r1",), azure=azure)
    assert rep["current"]["pr"]["median_pr_size"] is None
    assert rep["current"]["pr"]["opened"] == 1


def test_report_github_wildcard_matches_all_repos(tmp_path):
    github = {
        "prs": [
            {"source": "github", "repo": "o/a", "number": 1, "title": "a",
             "branch": "a", "author": "alice", "created": "2026-01-02T00:00:00Z",
             "state": "open"},
            {"source": "github", "repo": "o/b", "number": 2, "title": "b",
             "branch": "b", "author": "alice", "created": "2026-01-03T00:00:00Z",
             "state": "open"},
        ],
        "pr_comments": [],
    }
    rep = _report(tmp_path, months={"2026-01": []}, github_repos=("*",), github=github)
    assert rep["current"]["pr"]["opened"] == 2


def test_report_trend_and_retro(tmp_path):
    jira = {
        "tickets": [
            {"source": "jira", "key": "J-D1", "project": "J", "type": "Story",
             "status": "Done", "status_category": "done", "created": "2025-12-01T00:00:00Z",
             "updated": "2025-12-03T00:00:00Z", "closed": "2025-12-03T00:00:00Z"},
            {"source": "jira", "key": "J-J1", "project": "J", "type": "Story",
             "status": "Done", "status_category": "done", "created": "2026-01-01T00:00:00Z",
             "updated": "2026-01-03T00:00:00Z", "closed": "2026-01-03T00:00:00Z"},
            {"source": "jira", "key": "J-J2", "project": "J", "type": "Story",
             "status": "Open", "status_category": "open", "created": "2026-01-02T00:00:00Z",
             "updated": "2026-01-02T00:00:00Z", "closed": None},
        ],
        "ticket_comments": [],
    }
    github = {
        "prs": [
            {"source": "github", "repo": "o/r", "number": 10, "title": "J-D1",
             "branch": "j-d1", "author": "alice", "created": "2025-12-02T00:00:00Z",
             "merged_at": "2025-12-02T05:00:00Z", "state": "closed",
             "additions": 10, "deletions": 0},
            {"source": "github", "repo": "o/r", "number": 20, "title": "J-J1",
             "branch": "j-j1", "author": "alice", "created": "2026-01-02T00:00:00Z",
             "merged_at": "2026-01-02T12:00:00Z", "state": "closed",
             "additions": 10, "deletions": 0},
        ],
        "pr_comments": [
            {"source": "github", "repo": "o/r", "pr_number": 10, "kind": "review_comment",
             "author": "bob", "created": "2025-12-02T01:00:00Z", "body": "nit: rename"},
            {"source": "github", "repo": "o/r", "pr_number": 20, "kind": "review_comment",
             "author": "bob", "created": "2026-01-02T01:00:00Z", "body": "must fix"},
        ],
    }
    rep = _report(
        tmp_path, months={"2025-12": ["J-D1"], "2026-01": ["J-J1", "J-J2"]},
        github=github, jira=jira,
    )
    trend = rep["trend"]
    assert len(trend) == 6
    assert trend[0]["month"] == "2025-08" and trend[-1]["month"] == "2026-01"
    assert rep["current"]["tickets"]["completion_rate"] == 0.5
    text = "\n".join(rep["retro"])
    assert "80%" in text
    assert "blocker/major" in text
    assert "merge PR" in text
    assert "chưa phân loại" not in text


def test_report_repeated_comments(tmp_path):
    github = {
        "prs": [
            {"source": "github", "repo": "o/r", "number": 1, "title": "a",
             "branch": "a", "author": "alice", "created": "2026-01-02T00:00:00Z",
             "state": "open"},
            {"source": "github", "repo": "o/r", "number": 2, "title": "b",
             "branch": "b", "author": "alice", "created": "2026-01-03T00:00:00Z",
             "state": "open"},
        ],
        "pr_comments": [
            {"source": "github", "repo": "o/r", "pr_number": 1, "kind": "review_comment",
             "author": "bob", "created": "2026-01-02T01:00:00Z", "body": "must fix"},
            {"source": "github", "repo": "o/r", "pr_number": 2, "kind": "review_comment",
             "author": "bob", "created": "2026-01-03T01:00:00Z", "body": "Must  Fix"},
            {"source": "github", "repo": "o/r", "pr_number": 2, "kind": "review_comment",
             "author": "bob", "created": "2026-01-03T02:00:00Z", "body": "LGTM"},
            {"source": "github", "repo": "o/r", "pr_number": 1, "kind": "review_comment",
             "author": "dependabot[bot]", "created": "2026-01-02T03:00:00Z",
             "body": "must fix"},
            {"source": "github", "repo": "o/r", "pr_number": 1, "kind": "review_comment",
             "author": "bob", "created": "2026-01-02T04:00:00Z", "body": ""},
            {"source": "github", "repo": "o/r", "pr_number": 1, "kind": "review_comment",
             "author": "bob", "created": "2026-02-01T00:00:00Z", "body": "must fix"},
        ],
    }
    jira = {
        "tickets": [{"source": "jira", "key": "J-1", "project": "J", "type": "Story",
                     "status": "Open", "status_category": "open",
                     "created": "2026-01-01T00:00:00Z",
                     "updated": "2026-01-01T00:00:00Z", "closed": None}],
        "ticket_comments": [
            {"source": "jira", "ticket_key": "J-1", "author": "alice",
             "created": "2026-01-02T05:00:00Z", "body": "must fix"},
        ],
    }
    rep = _report(tmp_path, months={"2026-01": ["J-1"]}, github=github, jira=jira)
    rep_c = rep["repeated"]
    assert rep_c["group_count"] == 1 and rep_c["comment_count"] == 3
    item = rep_c["items"][0]
    assert item["label"] == "blocker"
    assert item["count"] == 3
    assert item["pr_count"] == 2 and item["ticket_count"] == 1
    assert item["body"].casefold() == "must fix"


def test_report_repeated_by_month_range(tmp_path):
    def pr(number):
        return {"source": "github", "repo": "o/r", "number": number, "title": f"PR {number}",
                "branch": f"b{number}", "author": "alice", "state": "open",
                "created": "2026-01-02T00:00:00Z"}

    pr_comments = [
        ("must fix", "2026-01-10T00:00:00Z", "bob"),
        ("Must  Fix", "2026-02-10T00:00:00Z", "bob"),
        ("must fix", "2026-02-20T00:00:00Z", "bob"),
        ("must fix", "2026-03-05T00:00:00Z", "bob"),
        ("LGTM", "2026-01-11T00:00:00Z", "bob"),
        ("LGTM", "2026-01-12T00:00:00Z", "bob"),
        ("unique note", "2026-01-13T00:00:00Z", "bob"),
        ("must fix", "2025-12-31T00:00:00Z", "bob"),
        ("must fix", "2026-04-01T00:00:00Z", "bob"),
        ("must fix", "2026-02-11T00:00:00Z", "dependabot[bot]"),
        ("", "2026-02-12T00:00:00Z", "bob"),
    ]
    github = {
        "prs": [pr(i) for i in range(1, len(pr_comments) + 1)],
        "pr_comments": [
            {"source": "github", "repo": "o/r", "pr_number": i, "kind": "review_comment",
             "author": author, "created": created, "body": body}
            for i, (body, created, author) in enumerate(pr_comments, start=1)
        ],
    }
    jira = {
        "tickets": [{"source": "jira", "key": "J-1", "project": "J", "type": "Story",
                     "status": "Open", "status_category": "open",
                     "created": "2026-01-01T00:00:00Z",
                     "updated": "2026-01-01T00:00:00Z", "closed": None}],
        "ticket_comments": [
            {"source": "jira", "ticket_key": "J-1", "author": "alice",
             "created": "2026-03-01T00:00:00Z", "body": "must fix"},
        ],
    }
    rep = _report(
        tmp_path, month="2026-01", to_month="2026-03",
        months={"2026-01": ["J-1"], "2026-02": ["J-1"], "2026-03": ["J-1"]},
        github=github, jira=jira,
    )
    out = rep["repeated_by_month"]
    assert out["months"] == ["2026-01", "2026-02", "2026-03"]
    assert out["min_count"] == 2
    assert out["group_count"] == 2
    assert out["comment_count"] == 7
    assert out["by_month"] == {
        "2026-01": {"comment_count": 3, "group_count": 2},
        "2026-02": {"comment_count": 2, "group_count": 1},
        "2026-03": {"comment_count": 2, "group_count": 1},
    }
    assert out["items"] == [
        {"body": "must fix", "label": "blocker", "count": 5,
         "pr_count": 4, "ticket_count": 1,
         "by_month": {"2026-01": 1, "2026-02": 2, "2026-03": 2}},
        {"body": "LGTM", "label": "praise", "count": 2,
         "pr_count": 2, "ticket_count": 0,
         "by_month": {"2026-01": 2, "2026-02": 0, "2026-03": 0}},
    ]


def test_repeated_by_month_uses_trend_window_in_single_month_mode(tmp_path):
    github = {
        "prs": [{"source": "github", "repo": "o/r", "number": 1, "title": "PR 1",
                 "branch": "p1", "author": "alice", "state": "open",
                 "created": "2026-02-01T00:00:00Z"}],
        "pr_comments": [
            {"source": "github", "repo": "o/r", "pr_number": 1, "kind": "review_comment",
             "author": "bob", "created": "2026-02-10T00:00:00Z", "body": "must fix"},
            {"source": "github", "repo": "o/r", "pr_number": 1, "kind": "review_comment",
             "author": "bob", "created": "2026-03-10T00:00:00Z", "body": "must fix"},
        ],
    }
    rep = _report(
        tmp_path, month="2026-03", prev_months=1,
        months={"2026-02": [], "2026-03": []}, github=github,
    )
    assert rep["months"] == ["2026-02", "2026-03"]
    assert rep["repeated"]["group_count"] == 0
    out = rep["repeated_by_month"]
    assert out["months"] == ["2026-02", "2026-03"]
    assert out["group_count"] == 1
    assert out["comment_count"] == 2
    assert out["by_month"] == {
        "2026-02": {"comment_count": 1, "group_count": 1},
        "2026-03": {"comment_count": 1, "group_count": 1},
    }
    assert out["items"][0]["by_month"] == {"2026-02": 1, "2026-03": 1}


def test_repeated_by_month_limits_items_but_counts_all_groups(tmp_path):
    bodies = []
    for i in range(11):
        bodies.extend([f"issue {i:02d}", f"issue {i:02d}"])
    github = {
        "prs": [{"source": "github", "repo": "o/r", "number": 1, "title": "PR 1",
                 "branch": "p1", "author": "alice", "state": "open",
                 "created": "2026-01-01T00:00:00Z"}],
        "pr_comments": [
            {"source": "github", "repo": "o/r", "pr_number": 1, "kind": "review_comment",
             "author": "bob",
             "created": f"2026-01-02T00:{i:02d}:00Z", "body": body}
            for i, body in enumerate(bodies)
        ],
    }
    rep = _report(tmp_path, months={"2026-01": []}, github=github)
    out = rep["repeated_by_month"]
    assert out["group_count"] == 11
    assert out["comment_count"] == 22
    assert len(out["items"]) == 10
    assert [item["body"] for item in out["items"]] == [f"issue {i:02d}" for i in range(10)]
    assert out["by_month"]["2026-01"] == {"comment_count": 22, "group_count": 11}


def test_report_azure_repo_identity_scoped_by_project(tmp_path):
    def pr(repo, number):
        return {"source": "azure", "repo": repo, "number": number, "title": "t",
                "branch": "b", "author": "alice", "state": "open",
                "created": "2026-01-02T00:00:00Z"}

    azure = {
        "prs": [pr("projA/r1", 1), pr("projB/r1", 1), pr("r1", 2)],
        "pr_comments": [],
    }
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    pinned = _report(tmp_path / "a", azure_repos=("projA/r1",), azure=azure)
    assert pinned["current"]["pr"]["opened"] == 1
    bare = _report(tmp_path / "b", azure_repos=("r1",), azure=azure)
    assert bare["current"]["pr"]["opened"] == 3
    (tmp_path / "c").mkdir()
    wild = _report(tmp_path / "c", azure_repos=("*",), azure=azure)
    assert wild["current"]["pr"]["opened"] == 3


def test_report_supplements_tickets_from_active_prs(tmp_path):
    github = {
        "prs": [
            {"source": "github", "repo": "o/r", "number": 1, "title": "J-2 fix",
             "branch": "j-2", "author": "alice", "state": "open",
             "created": "2026-01-05T00:00:00Z", "merged_at": None},
            {"source": "github", "repo": "o/r", "number": 2, "title": "J-4",
             "branch": "j-4", "author": "alice", "state": "closed",
             "created": "2025-12-10T00:00:00Z", "merged_at": "2025-12-12T00:00:00Z"},
            {"source": "github", "repo": "o/r", "number": 3, "title": "J-1",
             "branch": "j-1", "author": "alice", "state": "open",
             "created": "2026-01-01T00:00:00Z", "merged_at": None},
            {"source": "github", "repo": "o/r", "number": 4, "title": "chore",
             "branch": "c", "author": "alice", "state": "open",
             "created": "2026-01-05T00:00:00Z", "merged_at": None},
            {"source": "github", "repo": "o/r", "number": 5, "title": "J-6 old",
             "branch": "j-6", "author": "alice", "state": "open",
             "created": "2025-11-15T00:00:00Z", "merged_at": None},
            {"source": "github", "repo": "o/r", "number": 6, "title": "J-7 start",
             "branch": "j-7", "author": "alice", "state": "open",
             "created": "2026-01-01T00:00:00Z", "merged_at": None},
            {"source": "github", "repo": "o/r", "number": 7, "title": "J-8 end",
             "branch": "j-8", "author": "alice", "state": "open",
             "created": "2026-02-01T00:00:00Z", "merged_at": None},
            {"source": "github", "repo": "o/r", "number": 8, "title": "J-3 merge start",
             "branch": "j-3", "author": "alice", "state": "closed",
             "created": "2025-11-30T00:00:00Z", "merged_at": "2026-01-01T00:00:00Z"},
        ],
        "pr_comments": [
            {"source": "github", "repo": "o/r", "pr_number": 5, "kind": "review_comment",
             "author": "bob", "created": "2026-01-10T00:00:00Z", "body": "looks good"},
        ],
    }
    jira = {
        "tickets": [
            {"source": "jira", "key": "J-1", "project": "J", "type": "Story",
             "status": "Done", "status_category": "done",
             "created": "2026-01-01T00:00:00Z",
             "updated": "2026-01-03T00:00:00Z", "closed": "2026-01-03T00:00:00Z"},
            {"source": "jira", "key": "J-2", "project": "J", "type": "Bug",
             "status": "Open", "status_category": "open",
             "created": "2025-12-20T00:00:00Z",
             "updated": "2025-12-20T00:00:00Z", "closed": None},
            {"source": "jira", "key": "J-4", "project": "J", "type": "Story",
             "status": "Done", "status_category": "done",
             "created": "2025-12-01T00:00:00Z",
             "updated": "2025-12-12T00:00:00Z", "closed": "2025-12-12T00:00:00Z"},
            {"source": "jira", "key": "J-0", "project": "J", "type": "Story",
             "status": "Open", "status_category": "open",
             "created": "2025-12-01T00:00:00Z",
             "updated": "2025-12-01T00:00:00Z", "closed": None},
        ],
        "ticket_comments": [
            {"source": "jira", "ticket_key": "J-2", "author": "bob",
             "created": "2026-01-06T00:00:00Z", "body": "must fix"},
        ],
    }
    rep = _report(
        tmp_path, prev_months=1,
        months={"2025-12": ["J-0"], "2026-01": ["J-1"]},
        github=github, jira=jira,
    )
    assert rep["month_keys"] == {"J-1", "J-2", "J-7", "J-3"}
    assert "J-8" not in rep["month_keys"]
    tic = rep["current"]["tickets"]
    assert tic["in_list"] == 4
    assert tic["completion_rate"] == 0.25
    assert rep["current"]["comments"]["counts"]["blocker"] == 1
    assert sum(tic["difficulty_counts"].values()) == 2
    assert set(rep["frames"]["tickets"]["key"]) == {"J-0", "J-1", "J-2", "J-4"}
    assert rep["trend"][0]["month"] == "2025-12"
    assert rep["trend"][0]["tickets"]["in_list"] == 2  # J-0 + J-4 (not J-6 comment-only PR)


def test_report_supplement_key_without_ticket_record(tmp_path):
    github = {
        "prs": [{"source": "github", "repo": "o/r", "number": 1,
                 "title": "J-9 fix", "branch": "b", "author": "alice",
                 "state": "open", "created": "2026-01-05T00:00:00Z",
                 "merged_at": None}],
        "pr_comments": [],
    }
    rep = _report(tmp_path, months={"2026-01": []}, github=github)
    assert rep["month_keys"] == {"J-9"}
    assert rep["current"]["tickets"]["in_list"] == 1
    assert rep["current"]["tickets"]["completion_rate"] == 0.0


def test_report_supplement_backlog_key_uses_csv_prefix(tmp_path):
    github = {
        "prs": [{"source": "github", "repo": "o/r", "number": 1,
                 "title": "EX-2 fix", "branch": "b", "author": "alice",
                 "state": "open", "created": "2026-01-05T00:00:00Z",
                 "merged_at": None}],
        "pr_comments": [],
    }
    rep = _report(
        tmp_path, months={"2026-01": ["EX-1"]}, github=github, jira_projects=(),
    )
    assert rep["month_keys"] == {"EX-1", "EX-2"}


def test_build_team_report_reads_team_subdir(tmp_path):
    import shutil
    from pathlib import Path

    fixtures = Path(__file__).parent / "fixtures"
    root = tmp_path / "data"
    shutil.copytree(fixtures / "raw", root / "team-a")
    kwargs = {"teams_path": fixtures / "teams.yml", "teams_dir": fixtures / "teams"}
    flat = build_team_report("team-a", "2026-01", data_dir=fixtures / "raw", **kwargs)
    nested = build_team_report("team-a", "2026-01", data_dir=root, **kwargs)
    assert nested["current"] == flat["current"]
    assert flat["current"]["tickets"]["in_list"] > 0


def test_report_exposes_month_keys_by_month_and_links(tmp_path):
    github = {
        "prs": [{
            "source": "github", "repo": "o/r", "number": 1, "title": "J-2 fix",
            "branch": "j-2", "author": "alice", "state": "open",
            "created": "2026-01-02T00:00:00Z", "merged_at": None,
        }],
        "pr_comments": [],
    }
    jira = {
        "tickets": [
            {"source": "jira", "key": "J-1", "project": "J", "title": "T1",
             "status": "Done", "status_category": "done", "type": "Story",
             "created": "2025-12-01T00:00:00Z", "updated": "2025-12-02T00:00:00Z",
             "closed": "2025-12-02T00:00:00Z"},
            {"source": "jira", "key": "J-2", "project": "J", "title": "T2",
             "status": "Open", "status_category": "open", "type": "Story",
             "created": "2026-01-02T00:00:00Z", "updated": "2026-01-02T00:00:00Z",
             "closed": None},
        ],
        "ticket_comments": [{
            "source": "jira", "ticket_key": "J-1", "author": "a",
            "created": "2026-01-02T00:00:00Z", "body": "実装しました",
        }],
    }
    rep = _report(
        tmp_path, prev_months=1,
        months={"2025-12": ["J-1"], "2026-01": ["J-1"]},
        github=github, jira=jira,
    )
    assert rep["month_keys"] == {"J-1", "J-2"}
    assert rep["month_keys_by_month"] == {"2025-12": {"J-1"}, "2026-01": {"J-1", "J-2"}}
    assert list(rep["links"].columns) == ["ticket_key", "pr_source", "repo", "number"]
    assert list(rep["links"]["ticket_key"]) == ["J-2"]
    assert list(rep["frames"]["ticket_comments"]["phase"]) == ["implementation"]


def test_report_single_month_exposes_period_fields(tmp_path):
    rep = _report(tmp_path, month="2026-01", prev_months=1, months={"2026-01": []})
    assert rep["from_month"] == "2026-01"
    assert rep["to_month"] == "2026-01"
    assert rep["months"] == ["2025-12", "2026-01"]
    assert "month" not in rep


def test_report_range_rejects_bad_bounds(tmp_path):
    import pytest

    (tmp_path / "bad").mkdir()
    (tmp_path / "bad2").mkdir()
    (tmp_path / "order").mkdir()
    with pytest.raises(ValueError):
        _report(tmp_path / "bad", month="2026-13", months={"2026-01": []})
    with pytest.raises(ValueError):
        _report(tmp_path / "bad2", month="2026-01", to_month="2026-1", months={"2026-01": []})
    with pytest.raises(ValueError):
        _report(tmp_path / "order", month="2026-03", to_month="2026-01", months={"2026-01": []})


def test_report_range_mode_aggregates_across_months(tmp_path):
    github = {
        "prs": [
            {"source": "github", "repo": "o/r", "number": 1, "title": "J-1 fix",
             "branch": "j-1", "author": "alice", "state": "closed",
             "created": "2025-12-05T00:00:00Z", "merged_at": "2025-12-06T00:00:00Z"},
            {"source": "github", "repo": "o/r", "number": 2, "title": "J-2 fix",
             "branch": "j-2", "author": "alice", "state": "closed",
             "created": "2026-01-02T00:00:00Z", "merged_at": "2026-01-02T12:00:00Z"},
            {"source": "github", "repo": "o/r", "number": 3, "title": "chore",
             "branch": "chore", "author": "alice", "state": "open",
             "created": "2026-01-10T00:00:00Z", "merged_at": None},
        ],
        "pr_comments": [
            {"source": "github", "repo": "o/r", "pr_number": 1, "kind": "review_comment",
             "author": "bob", "created": "2025-12-05T10:00:00Z", "body": "LGTM"},
            {"source": "github", "repo": "o/r", "pr_number": 2, "kind": "review_comment",
             "author": "bob", "created": "2026-01-02T02:00:00Z", "body": "must fix"},
        ],
    }
    jira = {
        "tickets": [
            {"source": "jira", "key": "J-1", "project": "J", "title": "Dec done",
             "status": "Done", "status_category": "done", "type": "Story",
             "created": "2025-12-10T00:00:00Z", "updated": "2025-12-20T00:00:00Z",
             "closed": "2025-12-20T00:00:00Z"},
            {"source": "jira", "key": "J-2", "project": "J", "title": "Jan done",
             "status": "Done", "status_category": "done", "type": "Story",
             "created": "2026-01-02T00:00:00Z", "updated": "2026-01-03T00:00:00Z",
             "closed": "2026-01-03T00:00:00Z"},
            {"source": "jira", "key": "J-3", "project": "J", "title": "Jan open",
             "status": "Open", "status_category": "open", "type": "Bug",
             "created": "2026-01-05T00:00:00Z", "updated": "2026-01-05T00:00:00Z",
             "closed": None},
            {"source": "jira", "key": "J-4", "project": "J", "title": "Outside list",
             "status": "Open", "status_category": "open", "type": "Story",
             "created": "2026-01-06T00:00:00Z", "updated": "2026-01-06T00:00:00Z",
             "closed": None},
        ],
        "ticket_comments": [
            {"source": "jira", "ticket_key": "J-1", "author": "a",
             "created": "2025-12-15T00:00:00Z", "body": "minor"},
            {"source": "jira", "ticket_key": "J-2", "author": "a",
             "created": "2026-01-02T01:00:00Z", "body": "bug"},
        ],
    }
    rep = _report(
        tmp_path, month="2025-12", to_month="2026-01",
        months={"2025-12": ["J-1"], "2026-01": ["J-2", "J-3"]},
        github=github, jira=jira,
    )
    assert rep["from_month"] == "2025-12" and rep["to_month"] == "2026-01"
    assert rep["months"] == ["2025-12", "2026-01"]
    assert "month" not in rep
    assert rep["month_keys_by_month"] == {
        "2025-12": {"J-1"}, "2026-01": {"J-2", "J-3"},
    }
    assert rep["month_keys"] == {"J-1", "J-2", "J-3"}
    assert [t["month"] for t in rep["trend"]] == ["2025-12", "2026-01"]
    assert rep["trend"][0]["tickets"]["completion_rate"] == 1.0
    assert rep["trend"][1]["tickets"]["completion_rate"] == 0.5

    pr, com, tic = rep["current"]["pr"], rep["current"]["comments"], rep["current"]["tickets"]
    assert pr["opened"] == 3 and pr["merged"] == 2
    assert pr["median_merge_hours"] == 18.0
    assert com["total"] == 4
    assert com["counts"]["blocker"] == 1 and com["counts"]["major"] == 1
    assert tic["in_list"] == 3 and tic["closed_in_month"] == 2
    assert tic["completion_rate"] == 0.6667
    assert tic["median_lead_days"] == 5.5
    assert tic["tickets_with_blocker_ratio"] == 0.3333
    assert tic["median_prs_per_ticket"] == 1.0
    assert rep["examples"]["blocker"] == ["must fix"]
    assert rep["examples"]["praise"] == ["LGTM"]
    assert rep["retro"] == ["Tỷ lệ hoàn thành ticket trong kỳ dưới 80%."]
