import pandas as pd

from metrics.classify import LABELS, label_comments
from metrics.config import load_teams, load_ticket_keys, team_size, unique_sources
from metrics.difficulty import compute_difficulty
from metrics.join import attach_ticket_keys, link_prs_to_tickets
from metrics.normalize import load_all

# Default excluded issue types (editable)
EXCLUDED_ISSUE_TYPES = {"Epic", "Sub-task", "Sub-issue", "Subtask"}


def exclude_ticket_types(tickets: pd.DataFrame) -> pd.DataFrame:
    if tickets.empty or "type" not in tickets:
        return tickets
    return tickets[~tickets["type"].isin(EXCLUDED_ISSUE_TYPES)].copy()


def month_bounds(year_month: str) -> tuple[pd.Timestamp, pd.Timestamp]:
    start = pd.Timestamp(f"{year_month}-01", tz="UTC")
    end = start + pd.offsets.MonthBegin(1)
    return start, end


def _ratio(num, den):
    return round(num / den, 4) if den else None


def _median(series):
    s = pd.Series(series).dropna()
    return round(float(s.median()), 2) if len(s) else None


def pr_metrics(prs, pr_comments, start, end, member_count) -> dict:
    if prs.empty:
        return {
            "opened": 0, "merged": 0, "median_merge_hours": None,
            "median_first_review_hours": None, "median_comments_per_pr": None,
            "median_pr_size": None, "prs_with_ticket_ratio": None,
            "merged_per_member": 0.0 if member_count else None,
        }
    df = prs.copy()
    df["created"] = pd.to_datetime(prs["created"], utc=True)
    df["merged_at"] = pd.to_datetime(prs["merged_at"], utc=True)
    opened = df[df["created"].notna() & (df["created"] >= start) & (df["created"] < end)]
    merged = df[df["merged_at"].notna() & (df["merged_at"] >= start) & (df["merged_at"] < end)]

    merge_hours = ((merged["merged_at"] - merged["created"]).dt.total_seconds() / 3600)
    size = opened[["additions", "deletions"]].sum(axis=1, min_count=1)
    has_ticket = opened["ticket_keys"].map(lambda v: bool(v)) if "ticket_keys" in opened else pd.Series([False] * len(opened))

    first_review_hours = []
    comments_per_pr = []
    if not opened.empty:
        for _, row in opened.iterrows():
            if pr_comments is None or pr_comments.empty:
                continue
            match = pr_comments[
                (pr_comments["repo"] == row["repo"]) & (pr_comments["pr_number"] == row["number"])
            ]
            comments_per_pr.append(len(match))
            created = match["created"].dropna()
            if len(created):
                first_review_hours.append((created.min() - row["created"]).total_seconds() / 3600)

    return {
        "opened": int(len(opened)),
        "merged": int(len(merged)),
        "median_merge_hours": _median(merge_hours),
        "median_first_review_hours": _median(first_review_hours),
        "median_comments_per_pr": _median(comments_per_pr),
        "median_pr_size": _median(size),
        "prs_with_ticket_ratio": _ratio(int(has_ticket.sum()), len(opened)),
        "merged_per_member": round(len(merged) / member_count, 4) if member_count else None,
    }


def comment_metrics(pr_comments_labeled, ticket_comments_labeled, start, end) -> dict:
    frames = []
    for df in (pr_comments_labeled, ticket_comments_labeled):
        if df is not None and not df.empty:
            frames.append(df[["created", "label"]])
    if frames:
        allc = pd.concat(frames, ignore_index=True)
        allc = allc[allc["created"].notna() & (allc["created"] >= start) & (allc["created"] < end)]
    else:
        allc = pd.DataFrame(columns=["created", "label"])
    counts = {label: int((allc["label"] == label).sum()) for label in LABELS}
    total = int(len(allc))
    return {
        "counts": counts,
        "total": total,
        "blocker_major_ratio": _ratio(counts["blocker"] + counts["major"], total),
        "unclassified_ratio": _ratio(counts["unclassified"], total),
    }


def ticket_metrics(
    tickets, ticket_comments_labeled, links, prs, monthly_keys, start, end,
    open_long_days=30, member_count: int = 0,
) -> dict:
    in_list = len(monthly_keys)
    if tickets.empty:
        return {
            "in_list": in_list, "closed_in_month": 0, "completion_rate": None,
            "median_lead_days": None, "open_too_long": 0,
            "difficulty_counts": {"low": 0, "medium": 0, "high": 0},
            "tickets_with_blocker_ratio": None, "median_prs_per_ticket": None,
            "closed_per_member": 0.0 if member_count else None,
            "difficulty_breakdown": {}, "median_ticket_to_merge_days": None,
            "type_counts": {}, "status_counts": {},
        }
    t = tickets

    closed_in_month = int((
        t["key"].isin(monthly_keys)
        & (t["status_category"] == "done")
        & t["closed"].notna() & (t["closed"] >= start) & (t["closed"] < end)
    ).sum())

    closed_any = t[t["closed"].notna() & (t["closed"] >= start) & (t["closed"] < end)]
    lead = (closed_any["closed"] - closed_any["created"]).dt.total_seconds() / 86400
    median_lead_days = _median(lead)

    open_days = (end - t["created"]).dt.total_seconds() / 86400
    open_too_long = int(((t["status_category"] != "done") & t["created"].notna() & (open_days > open_long_days)).sum())

    diff_series = t["difficulty_level"] if "difficulty_level" in t else pd.Series([None] * len(t))
    difficulty_counts = {lvl: int((diff_series == lvl).sum()) for lvl in ("low", "medium", "high")}

    month_tickets = t[t["key"].isin(monthly_keys)]
    blocked_keys = set()
    if ticket_comments_labeled is not None and not ticket_comments_labeled.empty:
        blocked_keys = set(
            ticket_comments_labeled.loc[
                ticket_comments_labeled["label"].isin(["blocker", "major"]), "ticket_key"
            ]
        )
    flagged = int(month_tickets["key"].isin(blocked_keys).sum())

    counts_per_ticket = []
    for key in month_tickets["key"]:
        if links is None or links.empty:
            counts_per_ticket.append(0)
        else:
            counts_per_ticket.append(int((links["ticket_key"] == key).sum()))

    comp_cols = ["diff_points", "diff_comments", "diff_lines", "diff_files", "diff_days"]
    if not month_tickets.empty and all(c in month_tickets.columns for c in comp_cols):
        difficulty_breakdown = {
            c: round(float(month_tickets[c].astype(float).mean()), 2) for c in comp_cols
        }
    else:
        difficulty_breakdown = {}

    merge_days = []
    if (not month_tickets.empty and links is not None and not links.empty
            and prs is not None and not prs.empty and "merged_at" in prs):
        merged = links.merge(
            prs[["source", "repo", "number", "merged_at"]],
            left_on=["pr_source", "repo", "number"],
            right_on=["source", "repo", "number"],
            how="inner",
        )
        merged = merged[merged["ticket_key"].isin(monthly_keys) & merged["merged_at"].notna()]
        first_merge = merged.groupby("ticket_key")["merged_at"].min()
        created_map = month_tickets.set_index("key")["created"]
        for key, merged_at in first_merge.items():
            created = created_map.get(key)
            if pd.notna(created):
                merge_days.append((merged_at - created).total_seconds() / 86400)

    type_counts = (
        {str(k): int(v) for k, v in month_tickets["type"].astype("object").fillna("unknown").value_counts().items()}
        if "type" in month_tickets else {}
    )
    status_counts = (
        {str(k): int(v) for k, v in month_tickets["status"].astype("object").fillna("unknown").value_counts().items()}
        if "status" in month_tickets else {}
    )

    return {
        "in_list": in_list,
        "closed_in_month": closed_in_month,
        "completion_rate": _ratio(closed_in_month, in_list),
        "median_lead_days": median_lead_days,
        "open_too_long": open_too_long,
        "difficulty_counts": difficulty_counts,
        "tickets_with_blocker_ratio": _ratio(flagged, len(month_tickets)) if len(month_tickets) else None,
        "median_prs_per_ticket": _median(counts_per_ticket) if counts_per_ticket else None,
        "closed_per_member": round(closed_in_month / member_count, 4) if member_count else None,
        "difficulty_breakdown": difficulty_breakdown,
        "median_ticket_to_merge_days": _median(merge_days),
        "type_counts": type_counts,
        "status_counts": status_counts,
    }


def retro_points(current: dict, prev: dict | None) -> list[str]:
    lines = []
    cur_comments = current.get("comments") or {}
    cur_pr = current.get("pr") or {}
    cur_tickets = current.get("tickets") or {}

    completion = cur_tickets.get("completion_rate")
    if completion is not None and completion < 0.8:
        lines.append("Tỷ lệ hoàn thành ticket trong tháng dưới 80%.")

    unclassified = cur_comments.get("unclassified_ratio")
    if unclassified is not None and unclassified > 0.3:
        lines.append("Nhiều comment chưa phân loại (>30%) — nên bổ sung từ khóa.")

    if prev:
        prev_comments = prev.get("comments") or {}
        prev_pr = prev.get("pr") or {}
        cur_bm = cur_comments.get("blocker_major_ratio")
        prev_bm = prev_comments.get("blocker_major_ratio")
        if cur_bm is not None and prev_bm is not None and cur_bm - prev_bm >= 0.05:
            lines.append("Tỷ lệ comment blocker/major tăng so với tháng trước.")
        cur_merge = cur_pr.get("median_merge_hours")
        prev_merge = prev_pr.get("median_merge_hours")
        if cur_merge is not None and prev_merge and cur_merge >= prev_merge * 1.2:
            lines.append("Thời gian merge PR trung vị tăng so với tháng trước.")
    return lines


def _previous_month(year_month: str) -> str:
    start = pd.Timestamp(f"{year_month}-01", tz="UTC")
    return (start - pd.offsets.MonthBegin(1)).strftime("%Y-%m")


def build_team_report(
    team: str,
    year_month: str,
    data_dir="data/raw",
    teams_path="teams.yml",
    teams_dir="teams",
    prev_months: int = 5,
) -> dict:
    teams = load_teams(teams_path)
    cfg = teams[team]
    src = unique_sources({team: cfg})
    azure_repos = set(src["azure_repos"])
    github_repos = set(src["github_repos"])
    backlog_projects = set(src["backlog_projects"])
    jira_projects = set(src["jira_projects"])
    project_keys = sorted(backlog_projects | jira_projects)

    data = load_all(data_dir)
    prs = data["prs"]
    pr_mask = (
        ((prs["source"] == "azure") & prs["repo"].isin(azure_repos))
        | ((prs["source"] == "github") & prs["repo"].isin(github_repos))
    )
    prs = prs[pr_mask].copy()
    pr_comments = data["pr_comments"]
    pr_comments = pr_comments[
        ((pr_comments["source"] == "azure") & pr_comments["repo"].isin(azure_repos))
        | ((pr_comments["source"] == "github") & pr_comments["repo"].isin(github_repos))
    ].copy()

    start = pd.Timestamp(f"{year_month}-01", tz="UTC")
    months = [
        (start - pd.DateOffset(months=i)).strftime("%Y-%m")
        for i in range(prev_months, -1, -1)
    ]
    month_keys = {}
    for ym in months:
        try:
            month_keys[ym] = load_ticket_keys(team, ym, teams_dir=teams_dir)
        except FileNotFoundError:
            month_keys[ym] = set()
    all_month_keys = set().union(*month_keys.values()) if month_keys else set()

    tickets_all = data["tickets"]
    tickets = exclude_ticket_types(tickets_all[tickets_all["key"].isin(all_month_keys)].copy())
    team_keys = set(tickets["key"])
    ticket_comments = data["ticket_comments"]
    ticket_comments = ticket_comments[ticket_comments["ticket_key"].isin(team_keys)].copy()

    labeled_pc = label_comments(pr_comments)
    labeled_tc = label_comments(ticket_comments)

    prs = attach_ticket_keys(prs, project_keys)
    links = link_prs_to_tickets(prs, tickets)
    tickets = compute_difficulty(tickets, ticket_comments, links, prs)

    size = team_size(cfg)

    def metrics_for(ym: str) -> dict:
        s, e = month_bounds(ym)
        return {
            "pr": pr_metrics(prs, pr_comments, s, e, size),
            "comments": comment_metrics(labeled_pc, labeled_tc, s, e),
            "tickets": ticket_metrics(
                tickets, labeled_tc, links, prs, month_keys.get(ym, set()), s, e,
                member_count=size,
            ),
        }

    trend = [{"month": ym, **metrics_for(ym)} for ym in months]
    current = metrics_for(year_month)
    prev_ym = _previous_month(year_month)
    prev = metrics_for(prev_ym) if prev_ym in months else None
    s, e = month_bounds(year_month)
    return {
        "team": team,
        "month": year_month,
        "current": current,
        "trend": trend,
        "retro": retro_points(current, prev),
        "examples": _examples(labeled_pc, labeled_tc, s, e),
    }


def _examples(labeled_pc, labeled_tc, start, end, limit=2, max_len=160) -> dict:
    frames = []
    for df in (labeled_pc, labeled_tc):
        if df is not None and not df.empty:
            frames.append(df[["created", "label", "body"]])
    if not frames:
        return {}
    allc = pd.concat(frames, ignore_index=True)
    allc = allc[allc["created"].notna() & (allc["created"] >= start) & (allc["created"] < end)]
    out = {}
    for label in LABELS:
        rows = allc[allc["label"] == label]["body"].head(limit)
        if len(rows):
            out[label] = [str(b).strip()[:max_len] for b in rows]
    return out
