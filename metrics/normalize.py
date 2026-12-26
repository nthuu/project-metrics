import json
from pathlib import Path

import pandas as pd

from metrics.classify import is_bot

PR_COLUMNS = [
    "source", "repo", "number", "title", "description", "branch", "author", "state",
    "created", "merged_at", "closed_at", "reviewers", "files_changed", "additions",
    "deletions", "commits_count",
]
PR_COMMENT_COLUMNS = ["source", "repo", "pr_number", "kind", "author", "created", "file_path", "body", "is_bot"]
TICKET_COLUMNS = [
    "source", "key", "project", "title", "status", "status_category", "type", "priority",
    "points", "created", "updated", "closed", "assignee", "reporter", "labels",
]
TICKET_COMMENT_COLUMNS = ["source", "ticket_key", "author", "created", "body", "is_bot"]

PR_SOURCES = ("azure", "github")
TICKET_SOURCES = ("backlog", "jira")

DATE_COLUMNS = {
    "prs": ["created", "merged_at", "closed_at"],
    "pr_comments": ["created"],
    "tickets": ["created", "updated", "closed"],
    "ticket_comments": ["created"],
}


CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def write_csv_safe(df: pd.DataFrame, path) -> None:
    """Write CSV with spreadsheet-formula prefixes neutralized (CWE-1236)."""
    out = df.copy()
    for col in out.columns:
        if pd.api.types.is_string_dtype(out[col]) or out[col].dtype == object:
            out[col] = out[col].map(
                lambda v: "'" + v if isinstance(v, str) and v[:1] in CSV_FORMULA_PREFIXES else v
            )
    out.to_csv(path, index=False)


def _read_source(path: Path, key: str) -> list[dict]:
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as f:
        return json.load(f).get(key) or []


def load_all(data_dir="data/raw") -> dict[str, pd.DataFrame]:
    base = Path(data_dir)
    pr_rows, pr_comment_rows, ticket_rows, ticket_comment_rows = [], [], [], []
    for name in PR_SOURCES:
        path = base / f"{name}.json"
        pr_rows.extend(_read_source(path, "prs"))
        pr_comment_rows.extend(_read_source(path, "pr_comments"))
    for name in TICKET_SOURCES:
        path = base / f"{name}.json"
        ticket_rows.extend(_read_source(path, "tickets"))
        ticket_comment_rows.extend(_read_source(path, "ticket_comments"))

    frames = {
        "prs": (pr_rows, PR_COLUMNS),
        "pr_comments": (pr_comment_rows, PR_COMMENT_COLUMNS),
        "tickets": (ticket_rows, TICKET_COLUMNS),
        "ticket_comments": (ticket_comment_rows, TICKET_COMMENT_COLUMNS),
    }
    out = {}
    for name, (rows, columns) in frames.items():
        df = pd.DataFrame(rows, columns=columns)
        for col in DATE_COLUMNS[name]:
            df[col] = pd.to_datetime(df[col], utc=True, format="mixed", errors="coerce")
        if name in ("pr_comments", "ticket_comments"):
            df["is_bot"] = df["author"].fillna("").map(is_bot)
        out[name] = df
    return out
