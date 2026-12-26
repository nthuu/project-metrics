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
