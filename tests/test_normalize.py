import json

import pandas as pd

from metrics.normalize import load_all


def test_loads_and_parses_utc(tmp_path):
    (tmp_path / "github.json").write_text(json.dumps({
        "prs": [{"source": "github", "repo": "o/r", "number": 1, "created": "2026-01-02T03:04:05Z"}],
        "pr_comments": [],
    }), encoding="utf-8")
    (tmp_path / "jira.json").write_text(json.dumps({
        "tickets": [{
            "source": "jira", "key": "J-1",
            "created": "2026-01-02T12:04:05.000+0900",
        }],
        "ticket_comments": [],
    }), encoding="utf-8")
    data = load_all(tmp_path)
    assert data["prs"].loc[0, "created"] == pd.Timestamp("2026-01-02 03:04:05", tz="UTC")
    assert data["tickets"].loc[0, "created"] == pd.Timestamp("2026-01-02 03:04:05", tz="UTC")
    assert "description" in data["prs"].columns
    assert data["pr_comments"].empty and "file_path" in data["pr_comments"].columns


def test_missing_files_give_empty_frames(tmp_path):
    data = load_all(tmp_path)
    assert set(data) == {"prs", "pr_comments", "tickets", "ticket_comments"}
    assert data["prs"].empty and "merged_at" in data["prs"].columns


def test_mixed_timestamp_formats_across_sources(tmp_path):
    import json as _json

    (tmp_path / "azure.json").write_text(_json.dumps({
        "prs": [{"source": "azure", "repo": "r", "number": 1,
                 "created": "2026-01-02T03:04:05.1234567Z"}],
        "pr_comments": [],
    }), encoding="utf-8")
    (tmp_path / "github.json").write_text(_json.dumps({
        "prs": [{"source": "github", "repo": "o/r", "number": 2,
                 "created": "2026-01-02T03:04:05Z"}],
        "pr_comments": [],
    }), encoding="utf-8")
    (tmp_path / "backlog.json").write_text(_json.dumps({
        "tickets": [{"source": "backlog", "key": "B-1",
                     "created": "2026-01-02T03:04:05Z"}],
        "ticket_comments": [],
    }), encoding="utf-8")
    (tmp_path / "jira.json").write_text(_json.dumps({
        "tickets": [{"source": "jira", "key": "J-1",
                     "created": "2026-01-02T12:04:05.000+0900"}],
        "ticket_comments": [],
    }), encoding="utf-8")
    data = load_all(tmp_path)
    assert data["prs"]["created"].notna().all() and len(data["prs"]) == 2
    assert data["tickets"]["created"].notna().all() and len(data["tickets"]) == 2


def test_write_csv_safe_neutralizes_formula(tmp_path):
    from metrics.normalize import write_csv_safe

    df = pd.DataFrame({"body": ["=cmd()", "+1", "-x", "@y", "\tx", "normal", 3]})
    p = tmp_path / "out.csv"
    write_csv_safe(df, p)
    vals = pd.read_csv(p, dtype=str)["body"].tolist()
    assert vals[0] == "'=cmd()" and vals[1] == "'+1" and vals[2] == "'-x"
    assert vals[3] == "'@y" and vals[4] == "'\tx"
    assert vals[5] == "normal" and vals[6] == "3"


def test_write_csv_safe_all_string_dtype_column(tmp_path):
    from metrics.normalize import write_csv_safe

    df = pd.DataFrame({"body": pd.Series(["=1+1", "ok"], dtype="str")})
    p = tmp_path / "out.csv"
    write_csv_safe(df, p)
    vals = pd.read_csv(p, dtype=str)["body"].tolist()
    assert vals == ["'=1+1", "ok"]


def test_load_all_marks_bot_comments(tmp_path):
    (tmp_path / "github.json").write_text(json.dumps({
        "prs": [],
        "pr_comments": [
            {"source": "github", "repo": "o/r", "pr_number": 1, "author": "dependabot[bot]",
             "created": "2026-01-02T00:00:00Z", "body": "bump"},
            {"source": "github", "repo": "o/r", "pr_number": 1, "author": "alice",
             "created": "2026-01-02T00:00:00Z", "body": "LGTM"},
        ],
    }), encoding="utf-8")
    data = load_all(tmp_path)
    assert list(data["pr_comments"]["is_bot"]) == [True, False]
    assert "is_bot" in data["ticket_comments"].columns
