import pandas as pd

POINTS_WEIGHT = 1.0
COMMENT_WEIGHT = 0.5
LINES_DIVISOR = 100.0
FILES_DIVISOR = 10.0
DAYS_DIVISOR = 7.0
DIFFICULTY_LOW = 3.0
DIFFICULTY_HIGH = 8.0


def score_ticket(
    points: float | None,
    comment_count: int,
    changed_lines: int,
    changed_files: int,
    open_days: float,
) -> dict:
    p = points if pd.notna(points) else 0
    parts = {
        "diff_points": p * POINTS_WEIGHT,
        "diff_comments": comment_count * COMMENT_WEIGHT,
        "diff_lines": changed_lines / LINES_DIVISOR,
        "diff_files": changed_files / FILES_DIVISOR,
        "diff_days": open_days / DAYS_DIVISOR,
    }
    parts["difficulty_score"] = round(sum(parts.values()), 6)
    return parts


def level_for(score: float, low: float = DIFFICULTY_LOW, high: float = DIFFICULTY_HIGH) -> str:
    if score < low:
        return "low"
    if score < high:
        return "medium"
    return "high"


def _open_days(row) -> float:
    created = row.get("created")
    if pd.isna(created):
        return 0.0
    end = row.get("closed")
    if pd.isna(end):
        end = row.get("updated")
    if pd.isna(end):
        return 0.0
    days = (end - created).total_seconds() / 86400
    return max(days, 0.0)


def compute_difficulty(
    tickets: pd.DataFrame,
    ticket_comments: pd.DataFrame,
    links: pd.DataFrame,
    prs: pd.DataFrame,
) -> pd.DataFrame:
    out = tickets.copy()
    if out.empty:
        for col in ("diff_points", "diff_comments", "diff_lines", "diff_files",
                    "diff_days", "difficulty_score", "difficulty_level"):
            out[col] = pd.Series(dtype="object")
        return out

    comment_counts = (
        ticket_comments.groupby("ticket_key").size().to_dict()
        if not ticket_comments.empty and "ticket_key" in ticket_comments else {}
    )

    pr_stats = {}
    if not links.empty and not prs.empty:
        merged = links.merge(
            prs[["source", "repo", "number", "additions", "deletions", "files_changed"]],
            left_on=["pr_source", "repo", "number"],
            right_on=["source", "repo", "number"],
            how="inner",
        )
        merged["lines"] = merged["additions"].fillna(0) + merged["deletions"].fillna(0)
        merged["files"] = merged["files_changed"].fillna(0)
        agg = merged.groupby("ticket_key")[["lines", "files"]].sum()
        pr_stats = agg.to_dict("index")

    rows = []
    for _, row in out.iterrows():
        stats = pr_stats.get(row["key"], {"lines": 0, "files": 0})
        score = score_ticket(
            row.get("points"),
            int(comment_counts.get(row["key"], 0)),
            int(stats["lines"]),
            int(stats["files"]),
            _open_days(row),
        )
        score["difficulty_level"] = level_for(score["difficulty_score"])
        rows.append(score)

    for col in ("diff_points", "diff_comments", "diff_lines", "diff_files",
                "diff_days", "difficulty_score", "difficulty_level"):
        out[col] = [r[col] for r in rows]
    return out
