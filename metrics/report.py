import re
from pathlib import Path

import pandas as pd

from metrics.classify import LABELS, filter_comments
from metrics.config import (
    load_teams, months_window, previous_month, team_size, team_sources, ticket_keys_by_month,
)
from metrics.difficulty import compute_difficulty
from metrics.join import attach_ticket_keys, link_prs_to_tickets
from metrics.normalize import load_all, write_csv_safe

# Default excluded issue types (editable)
EXCLUDED_ISSUE_TYPES = {"Epic", "Sub-task", "Sub-issue", "Subtask"}
OPEN_LONG_DAYS = 30

PROCESSED_FILES = {
    "tickets": "tickets.csv",
    "prs": "prs.csv",
    "pr_comments": "pr_comments_classified.csv",
    "ticket_comments": "ticket_comments_classified.csv",
}

_MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def _check_month(value: str) -> None:
    if not isinstance(value, str) or not _MONTH_RE.match(value):
        raise ValueError(f"invalid month: {value!r}")


def _range_months(from_month: str, to_month: str) -> list[str]:
    periods = pd.date_range(f"{from_month}-01", f"{to_month}-01", freq="MS")
    return [p.strftime("%Y-%m") for p in periods]


def _matches_azure_repo(series: pd.Series, selectors) -> pd.Series:
    """Azure repo identity is `project/repo`. A bare selector (`repo`) matches any
    project's repo of that name; a pinned selector (`project/repo`) matches exactly;
    `*` matches every Azure repo."""
    sel = set(selectors)
    if "*" in sel:
        return pd.Series(True, index=series.index)
    hit = series.isin(sel)
    bare = {s for s in sel if "/" not in s}
    if bare:
        hit = hit | series.str.rsplit("/", n=1).str[-1].isin(bare)
    return hit


def _matches_repo(series: pd.Series, selectors) -> pd.Series:
    sel = set(selectors)
    if "*" in sel:
        return pd.Series(True, index=series.index)
    return series.isin(sel)


def _pr_ticket_keys_in_month(prs: pd.DataFrame, start, end) -> set[str]:
    """Ticket keys attached to PRs created or merged within [start, end)."""
    if prs is None or prs.empty or "ticket_keys" not in prs:
        return set()
    created = pd.to_datetime(prs["created"], utc=True)
    merged = pd.to_datetime(prs["merged_at"], utc=True)
    active = ((created >= start) & (created < end)) | ((merged >= start) & (merged < end))
    out: set[str] = set()
    for keys in prs.loc[active, "ticket_keys"]:
        out.update(keys or [])
    return out


def _exclude_ticket_types(tickets: pd.DataFrame) -> pd.DataFrame:
    if tickets.empty or "type" not in tickets:
        return tickets
    return tickets[~tickets["type"].isin(EXCLUDED_ISSUE_TYPES)].copy()


def _month_bounds(year_month: str) -> tuple[pd.Timestamp, pd.Timestamp]:
    start = pd.Timestamp(f"{year_month}-01", tz="UTC")
    end = start + pd.offsets.MonthBegin(1)
    return start, end


def _ratio(num, den):
    return round(num / den, 4) if den else None


def _median(series):
    s = pd.Series(series).dropna()
    return round(float(s.median()), 2) if len(s) else None


def _pr_metrics(prs, pr_comments, start, end, member_count) -> dict:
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
    has_ticket = (
        opened["ticket_keys"].map(bool) if "ticket_keys" in opened
        else pd.Series(False, index=opened.index)
    )

    keyed_comments = pd.DataFrame(columns=["source", "repo", "pr_number", "created"])
    if pr_comments is not None and not pr_comments.empty and not opened.empty:
        keyed_comments = pr_comments[["source", "repo", "pr_number", "created"]].copy()
        keyed_comments["created"] = pd.to_datetime(keyed_comments["created"], utc=True)

    first_review_hours = []
    comments_per_pr = []
    for _, row in opened.iterrows():
        match = keyed_comments[
            (keyed_comments["source"] == row["source"])
            & (keyed_comments["repo"] == row["repo"])
            & (keyed_comments["pr_number"] == row["number"])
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


def _comment_metrics(pr_comments, ticket_comments, start, end) -> dict:
    frames = []
    for df in (pr_comments, ticket_comments):
        if df is not None and not df.empty:
            labeled = df[df["label"].notna()][["created", "label"]]
            if not labeled.empty:
                frames.append(labeled)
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


def _ticket_metrics(
    tickets, ticket_comments, links, prs, in_list, start, end,
    open_long_days, member_count,
) -> dict:
    if tickets.empty:
        return {
            "in_list": in_list, "closed_in_month": 0,
            "completion_rate": _ratio(0, in_list),
            "median_lead_days": None, "open_too_long": 0,
            "difficulty_counts": {"low": 0, "medium": 0, "high": 0},
            "tickets_with_blocker_ratio": None, "median_prs_per_ticket": None,
            "closed_per_member": 0.0 if member_count else None,
            "difficulty_breakdown": {}, "median_ticket_to_merge_days": None,
            "type_counts": {}, "status_counts": {},
        }
    t = tickets

    closed_in_window = t["closed"].notna() & (t["closed"] >= start) & (t["closed"] < end)
    closed_in_month = int((closed_in_window & (t["status_category"] == "done")).sum())
    lead = (t.loc[closed_in_window, "closed"] - t.loc[closed_in_window, "created"]).dt.total_seconds() / 86400
    median_lead_days = _median(lead)

    open_days = (end - t["created"]).dt.total_seconds() / 86400
    open_too_long = int(((t["status_category"] != "done") & t["created"].notna() & (open_days > open_long_days)).sum())

    diff_series = t["difficulty_level"] if "difficulty_level" in t else pd.Series([None] * len(t))
    difficulty_counts = {lvl: int((diff_series == lvl).sum()) for lvl in ("low", "medium", "high")}

    blocked_keys = set()
    if ticket_comments is not None and not ticket_comments.empty:
        blocked_keys = set(
            ticket_comments.loc[
                ticket_comments["label"].notna()
                & ticket_comments["label"].isin(["blocker", "major"]),
                "ticket_key",
            ]
        )
    flagged = int(t["key"].isin(blocked_keys).sum())

    counts_per_ticket = [
        int((links["ticket_key"] == key).sum()) if links is not None and not links.empty else 0
        for key in t["key"]
    ]

    comp_cols = ["diff_points", "diff_comments", "diff_lines", "diff_files", "diff_days"]
    if all(c in t.columns for c in comp_cols):
        difficulty_breakdown = {c: round(float(t[c].astype(float).mean()), 2) for c in comp_cols}
    else:
        difficulty_breakdown = {}

    merge_days = []
    if (links is not None and not links.empty and prs is not None and not prs.empty
            and "merged_at" in prs):
        merged = links.merge(
            prs[["source", "repo", "number", "merged_at"]],
            left_on=["pr_source", "repo", "number"],
            right_on=["source", "repo", "number"],
            how="inner",
        )
        merged = merged[merged["ticket_key"].isin(set(t["key"])) & merged["merged_at"].notna()]
        first_merge = merged.groupby("ticket_key")["merged_at"].min()
        created_map = t.set_index("key")["created"]
        for key, merged_at in first_merge.items():
            created = created_map.get(key)
            if pd.notna(created):
                merge_days.append((merged_at - created).total_seconds() / 86400)

    type_counts = (
        {str(k): int(v) for k, v in t["type"].astype("object").fillna("unknown").value_counts().items()}
        if "type" in t else {}
    )
    status_counts = (
        {str(k): int(v) for k, v in t["status"].astype("object").fillna("unknown").value_counts().items()}
        if "status" in t else {}
    )

    return {
        "in_list": in_list,
        "closed_in_month": closed_in_month,
        "completion_rate": _ratio(closed_in_month, in_list),
        "median_lead_days": median_lead_days,
        "open_too_long": open_too_long,
        "difficulty_counts": difficulty_counts,
        "tickets_with_blocker_ratio": _ratio(flagged, len(t)) if len(t) else None,
        "median_prs_per_ticket": _median(counts_per_ticket) if counts_per_ticket else None,
        "closed_per_member": round(closed_in_month / member_count, 4) if member_count else None,
        "difficulty_breakdown": difficulty_breakdown,
        "median_ticket_to_merge_days": _median(merge_days),
        "type_counts": type_counts,
        "status_counts": status_counts,
    }


def _retro_points(current: dict, prev: dict | None) -> list[str]:
    lines = []
    cur_comments = current.get("comments") or {}
    cur_pr = current.get("pr") or {}
    cur_tickets = current.get("tickets") or {}

    completion = cur_tickets.get("completion_rate")
    if completion is not None and completion < 0.8:
        lines.append("Tỷ lệ hoàn thành ticket trong kỳ dưới 80%.")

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


def _examples(pr_comments, ticket_comments, start, end, limit=2, max_len=160) -> dict:
    frames = []
    for df in (pr_comments, ticket_comments):
        if df is not None and not df.empty:
            labeled = df[df["label"].notna()][["created", "label", "body"]]
            if not labeled.empty:
                frames.append(labeled)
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


def _group_comments(pr_comments, ticket_comments, start, end) -> dict:
    groups = {}
    for kind, df in (("pr", pr_comments), ("ticket", ticket_comments)):
        if df is None or df.empty:
            continue
        mask = (
            df["label"].notna()
            & df["created"].notna()
            & (df["created"] >= start)
            & (df["created"] < end)
        )
        for _, row in df[mask].iterrows():
            text = " ".join(str(row["body"] or "").split())
            key = text.casefold()
            if not key:
                continue
            g = groups.get(key)
            if g is None:
                g = {"body": text, "label": row["label"], "count": 0,
                     "pr_count": 0, "ticket_count": 0, "by_month": {}}
                groups[key] = g
            g["count"] += 1
            g[f"{kind}_count"] += 1
            ym = row["created"].strftime("%Y-%m")
            g["by_month"][ym] = g["by_month"].get(ym, 0) + 1
    return groups


def _repeated_comments(pr_comments, ticket_comments, start, end,
                       min_count: int = 2, limit: int = 10) -> dict:
    groups = _group_comments(pr_comments, ticket_comments, start, end)
    dup = [g for g in groups.values() if g["count"] >= min_count]
    dup.sort(key=lambda g: (-g["count"], g["body"].casefold()))
    items = [
        {k: g[k] for k in ("body", "label", "count", "pr_count", "ticket_count")}
        for g in dup[:limit]
    ]
    return {
        "items": items,
        "comment_count": sum(g["count"] for g in dup),
        "group_count": len(dup),
        "min_count": min_count,
    }


def _repeated_comments_by_month(pr_comments, ticket_comments, months,
                                min_count: int = 2, limit: int = 10) -> dict:
    months = list(months)
    if not months:
        return {
            "months": [],
            "by_month": {},
            "items": [],
            "comment_count": 0,
            "group_count": 0,
            "min_count": min_count,
        }
    start, _ = _month_bounds(months[0])
    _, end = _month_bounds(months[-1])
    groups = _group_comments(pr_comments, ticket_comments, start, end)
    dup = [g for g in groups.values() if g["count"] >= min_count]
    dup.sort(key=lambda g: (-g["count"], g["body"].casefold()))
    by_month = {ym: {"comment_count": 0, "group_count": 0} for ym in months}
    for g in dup:
        for ym in months:
            n = g["by_month"].get(ym, 0)
            if n:
                by_month[ym]["comment_count"] += n
                by_month[ym]["group_count"] += 1
    items = [
        {
            "body": g["body"],
            "label": g["label"],
            "count": g["count"],
            "pr_count": g["pr_count"],
            "ticket_count": g["ticket_count"],
            "by_month": {ym: g["by_month"].get(ym, 0) for ym in months},
        }
        for g in dup[:limit]
    ]
    return {
        "months": months,
        "by_month": by_month,
        "items": items,
        "comment_count": sum(g["count"] for g in dup),
        "group_count": len(dup),
        "min_count": min_count,
    }


def build_team_report(
    team: str,
    from_month: str,
    to_month: str | None = None,
    data_dir="data/raw",
    teams_path="teams.yml",
    teams_dir="teams",
    prev_months: int = 5,
) -> dict:
    _check_month(from_month)
    if to_month is not None:
        _check_month(to_month)
        if to_month < from_month:
            raise ValueError(f"from_month {from_month} is after to_month {to_month}")
    single = to_month is None
    period_to = to_month or from_month

    teams = load_teams(teams_path)
    cfg = teams[team]
    src = team_sources(cfg)
    azure_repos = set(src["azure_repos"])
    github_repos = set(src["github_repos"])

    team_dir = Path(data_dir) / team
    data = load_all(team_dir if team_dir.is_dir() else data_dir)
    prs = data["prs"]
    pr_mask = (
        ((prs["source"] == "azure") & _matches_azure_repo(prs["repo"], azure_repos))
        | ((prs["source"] == "github") & _matches_repo(prs["repo"], github_repos))
    )
    prs = prs[pr_mask].copy()
    pr_comments = data["pr_comments"]
    pr_comments = pr_comments[
        ((pr_comments["source"] == "azure")
         & _matches_azure_repo(pr_comments["repo"], azure_repos))
        | ((pr_comments["source"] == "github") & _matches_repo(pr_comments["repo"], github_repos))
    ].copy()

    months = months_window(from_month, prev_months + 1) if single else _range_months(from_month, period_to)
    scope_months = [from_month] if single else months
    month_keys = ticket_keys_by_month(team, months, teams_dir=teams_dir)
    # Backlog is fetched by ticket ID; CSV keys provide its project prefixes.
    csv_prefixes = {k.split("-", 1)[0] for keys in month_keys.values() for k in keys if "-" in k}
    project_keys = sorted(set(src["jira_projects"]) | csv_prefixes)
    prs = attach_ticket_keys(prs, project_keys)

    for ym in months:
        s_ym, e_ym = _month_bounds(ym)
        month_keys[ym] = month_keys.get(ym, set()) | _pr_ticket_keys_in_month(prs, s_ym, e_ym)
    all_month_keys = set().union(*month_keys.values()) if month_keys else set()
    scope_keys = set().union(*(month_keys.get(ym, set()) for ym in scope_months)) if scope_months else set()

    tickets = _exclude_ticket_types(data["tickets"])
    tickets = tickets[tickets["key"].isin(all_month_keys)].copy()
    ticket_comments = data["ticket_comments"]
    ticket_comments = ticket_comments[ticket_comments["ticket_key"].isin(set(tickets["key"]))].copy()

    pr_comments = filter_comments(pr_comments)
    ticket_comments = filter_comments(ticket_comments)

    links = link_prs_to_tickets(prs, tickets)
    tickets = compute_difficulty(tickets, ticket_comments, links, prs)

    size = team_size(cfg)

    def metrics_for(ym: str) -> dict:
        s, e = _month_bounds(ym)
        keys = month_keys.get(ym, set())
        month_tickets = tickets[tickets["key"].isin(keys)]
        return {
            "pr": _pr_metrics(prs, pr_comments, s, e, size),
            "comments": _comment_metrics(pr_comments, ticket_comments, s, e),
            "tickets": _ticket_metrics(
                month_tickets, ticket_comments, links, prs, len(keys), s, e,
                OPEN_LONG_DAYS, size,
            ),
        }

    trend = [{"month": ym, **metrics_for(ym)} for ym in months]
    if single:
        current = metrics_for(from_month)
        prev_ym = previous_month(from_month)
        prev = metrics_for(prev_ym) if prev_ym in months else None
    else:
        start, _ = _month_bounds(from_month)
        _, end = _month_bounds(period_to)
        current = {
            "pr": _pr_metrics(prs, pr_comments, start, end, size),
            "comments": _comment_metrics(pr_comments, ticket_comments, start, end),
            "tickets": _ticket_metrics(
                tickets[tickets["key"].isin(scope_keys)], ticket_comments, links, prs,
                len(scope_keys), start, end, OPEN_LONG_DAYS, size,
            ),
        }
        prev = None
    s = _month_bounds(from_month)[0]
    e = _month_bounds(period_to)[1]
    month_list = [t["month"] for t in trend]
    return {
        "team": team,
        "from_month": from_month,
        "to_month": period_to,
        "months": months,
        "current": current,
        "trend": trend,
        "retro": _retro_points(current, prev),
        "examples": _examples(pr_comments, ticket_comments, s, e),
        "repeated": _repeated_comments(pr_comments, ticket_comments, s, e),
        "repeated_by_month": _repeated_comments_by_month(
            pr_comments, ticket_comments, month_list,
        ),
        "month_keys": scope_keys,
        "month_keys_by_month": {ym: set(keys) for ym, keys in month_keys.items()},
        "links": links,
        "frames": {
            "tickets": tickets,
            "prs": prs,
            "pr_comments": pr_comments,
            "ticket_comments": ticket_comments,
        },
    }


def write_processed_csvs(report: dict, out_dir) -> dict[str, Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = {}
    for key, filename in PROCESSED_FILES.items():
        path = out / filename
        write_csv_safe(report["frames"][key], path)
        paths[key] = path
    return paths
