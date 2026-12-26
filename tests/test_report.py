import pandas as pd

from metrics.report import comment_metrics, month_bounds, pr_metrics, retro_points, ticket_metrics


def ts(s):
    return pd.Timestamp(s, tz="UTC")


def test_month_bounds():
    s, e = month_bounds("2026-01")
    assert s == ts("2026-01-01") and e == ts("2026-02-01")


def test_pr_metrics_basic():
    prs = pd.DataFrame([
        {"source": "github", "repo": "o/r", "number": 1,
         "created": ts("2026-01-02"), "merged_at": ts("2026-01-02 12:00"),
         "additions": 10, "deletions": 20, "ticket_keys": ["P-1"]},
        {"source": "github", "repo": "o/r", "number": 2,
         "created": ts("2026-01-05"), "merged_at": pd.NaT,
         "additions": 30, "deletions": 40, "ticket_keys": []},
    ])
    comments = pd.DataFrame([
        {"repo": "o/r", "pr_number": 1, "created": ts("2026-01-02 02:00")},
    ])
    m = pr_metrics(prs, comments, ts("2026-01-01"), ts("2026-02-01"), member_count=2)
    assert m["opened"] == 2 and m["merged"] == 1
    assert m["median_merge_hours"] == 12.0
    assert m["median_first_review_hours"] == 2.0
    assert m["median_pr_size"] == 50
    assert m["prs_with_ticket_ratio"] == 0.5
    assert m["merged_per_member"] == 0.5


def test_comment_metrics_labels_and_priority():
    pr_c = pd.DataFrame([
        {"created": ts("2026-01-03"), "label": "blocker"},
        {"created": ts("2026-01-04"), "label": "nit"},
        {"created": ts("2026-02-01"), "label": "major"},
    ])
    t_c = pd.DataFrame([
        {"created": ts("2026-01-05"), "label": "unclassified"},
    ])
    m = comment_metrics(pr_c, t_c, ts("2026-01-01"), ts("2026-02-01"))
    assert m["counts"]["blocker"] == 1 and m["counts"]["praise"] == 0
    assert m["total"] == 3
    assert m["blocker_major_ratio"] == round(1 / 3, 4)
    assert m["unclassified_ratio"] == round(1 / 3, 4)


def test_ticket_metrics_completion_and_open_long():
    tickets = pd.DataFrame([
        {"source": "jira", "key": "J-1", "status_category": "done",
         "created": ts("2026-01-01"), "updated": ts("2026-01-03"),
         "closed": ts("2026-01-03"), "difficulty_level": "high"},
        {"source": "jira", "key": "J-2", "status_category": "open",
         "created": ts("2025-12-01"), "updated": ts("2026-01-02"),
         "closed": pd.NaT, "difficulty_level": "low"},
    ])
    links = pd.DataFrame(columns=["ticket_key", "pr_source", "repo", "number"])
    tc = pd.DataFrame(columns=["ticket_key", "created", "author", "body", "label"])
    m = ticket_metrics(tickets, tc, links, pd.DataFrame(), {"J-1", "J-2"},
                       ts("2026-01-01"), ts("2026-02-01"))
    assert m["in_list"] == 2 and m["closed_in_month"] == 1
    assert m["completion_rate"] == 0.5
    assert m["median_lead_days"] == 2.0
    assert m["open_too_long"] == 1
    assert m["difficulty_counts"] == {"low": 1, "medium": 0, "high": 1}


def test_retro_points_rules():
    cur = {
        "comments": {"blocker_major_ratio": 0.3, "unclassified_ratio": 0.4},
        "pr": {"median_merge_hours": 24},
        "tickets": {"completion_rate": 0.5},
    }
    prev = {
        "comments": {"blocker_major_ratio": 0.2},
        "pr": {"median_merge_hours": 10},
    }
    lines = retro_points(cur, prev)
    text = "\n".join(lines)
    assert "80%" in text
    assert "blocker/major" in text
    assert "merge PR" in text
    assert "chưa phân loại" in text


def test_pr_metrics_azure_unknown_size_not_zero():
    prs = pd.DataFrame([{
        "source": "azure", "repo": "r", "number": 1,
        "created": ts("2026-01-02"), "merged_at": pd.NaT,
        "additions": None, "deletions": None, "ticket_keys": [],
    }])
    comments = pd.DataFrame(columns=["repo", "pr_number", "created"])
    m = pr_metrics(prs, comments, ts("2026-01-01"), ts("2026-02-01"), 1)
    assert m["median_pr_size"] is None


def test_exclude_ticket_types_default():
    from metrics.report import exclude_ticket_types

    t = pd.DataFrame([
        {"key": "J-1", "type": "Story"},
        {"key": "J-2", "type": "Epic"},
        {"key": "J-3", "type": "Sub-task"},
    ])
    assert list(exclude_ticket_types(t)["key"]) == ["J-1"]


def test_build_team_report_scopes_to_monthly_list(tmp_path):
    import json

    from metrics.report import build_team_report

    teams = tmp_path / "teams.yml"
    teams.write_text(
        "teams:\n"
        "  t:\n"
        "    members: [{name: a}]\n"
        "    azure: {repos: []}\n"
        "    github: {repos: []}\n"
        "    backlog: {projects: []}\n"
        "    jira: {projects: [J]}\n",
        encoding="utf-8",
    )
    tdir = tmp_path / "teams" / "t"
    tdir.mkdir(parents=True)
    (tdir / "tickets-2026-01.csv").write_text("key\nJ-1\n", encoding="utf-8")
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "jira.json").write_text(json.dumps({
        "tickets": [
            {"source": "jira", "key": "J-1", "project": "J", "type": "Story",
             "status_category": "done", "created": "2026-01-01T00:00:00Z",
             "updated": "2026-01-02T00:00:00Z", "closed": "2026-01-02T00:00:00Z"},
            {"source": "jira", "key": "J-9", "project": "J", "type": "Story",
             "status_category": "open", "created": "2025-11-01T00:00:00Z",
             "updated": "2026-01-02T00:00:00Z", "closed": None},
        ],
        "ticket_comments": [
            {"source": "jira", "ticket_key": "J-1", "author": "a",
             "created": "2026-01-01T12:00:00Z", "body": "must fix"},
            {"source": "jira", "ticket_key": "J-9", "author": "a",
             "created": "2026-01-01T12:00:00Z", "body": "bug"},
        ],
    }), encoding="utf-8")
    rep = build_team_report("t", "2026-01", data_dir=raw, teams_path=teams,
                            teams_dir=tmp_path / "teams")
    tic = rep["current"]["tickets"]
    assert tic["in_list"] == 1 and tic["closed_in_month"] == 1
    assert sum(tic["difficulty_counts"].values()) == 1
    assert tic["closed_per_member"] == 1.0
    assert tic["open_too_long"] == 0
    assert rep["current"]["comments"]["counts"]["blocker"] == 1
    assert "blocker" in rep["examples"]
    assert "difficulty_breakdown" in tic
