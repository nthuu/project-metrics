import pandas as pd

from metrics.difficulty import compute_difficulty, level_for, score_ticket


def test_score_components():
    s = score_ticket(5, 2, 300, 10, 7)
    assert s["diff_points"] == 5
    assert s["diff_comments"] == 1.0
    assert s["diff_lines"] == 3.0
    assert s["diff_files"] == 1.0
    assert s["diff_days"] == 1.0
    assert s["difficulty_score"] == 11.0
    assert score_ticket(None, 0, 0, 0, 0)["difficulty_score"] == 0.0


def test_levels():
    assert level_for(2.9) == "low"
    assert level_for(3.0) == "medium"
    assert level_for(8.0) == "high"


def test_compute_difficulty_aggregates_comments_and_prs():
    tickets = pd.DataFrame([{
        "key": "PROJ-1", "points": 3,
        "created": pd.Timestamp("2026-01-01", tz="UTC"),
        "updated": pd.Timestamp("2026-01-05", tz="UTC"),
        "closed": pd.NaT,
    }])
    comments = pd.DataFrame([{"ticket_key": "PROJ-1"}, {"ticket_key": "PROJ-1"}])
    links = pd.DataFrame([
        {"ticket_key": "PROJ-1", "pr_source": "github", "repo": "o/r", "number": 1},
        {"ticket_key": "PROJ-1", "pr_source": "github", "repo": "o/r", "number": 2},
    ])
    prs = pd.DataFrame([
        {"source": "github", "repo": "o/r", "number": 1,
         "additions": 40, "deletions": 60, "files_changed": 5},
        {"source": "github", "repo": "o/r", "number": 2,
         "additions": 10, "deletions": 0, "files_changed": 1},
    ])
    out = compute_difficulty(tickets, comments, links, prs).iloc[0]
    assert out["diff_comments"] == 1.0
    assert out["diff_lines"] == 1.1
    assert out["diff_files"] == 0.6
    assert out["diff_days"] == 4 / 7
    assert out["difficulty_score"] == round(3 + 1.0 + 1.1 + 0.6 + 4 / 7, 6)
    assert out["difficulty_level"] == "medium"
