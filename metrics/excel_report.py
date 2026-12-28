import datetime as dt
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

from metrics.normalize import CSV_FORMULA_PREFIXES

MAX_CELL_LEN = 32767

HEADERS_TICKET = [
    "Key", "Nguồn", "Loại", "Tiêu đề", "Status", "Priority", "Points",
    "Tạo lúc (UTC)", "Cập nhật lúc (UTC)", "Đóng lúc (UTC)", "Lead time (ngày)",
    "Độ khó", "Điểm độ khó", "Số comment", "Comment blocker/major", "Số PR liên kết",
]
HEADERS_ACTIVE = [
    "Tháng", "Key", "Tiêu đề", "Status", "Đóng lúc (UTC)",
    "Số comment trong tháng", "Số PR trong tháng",
]
HEADERS_LOG = ["Ticket key", "Nguồn", "Ngày giờ (UTC)", "Nội dung"]
HEADERS_PR = [
    "Nguồn", "Repo", "Số PR", "Tiêu đề", "Trạng thái", "Tạo lúc (UTC)",
    "Merge lúc (UTC)", "Ticket key", "Ticket tiêu đề", "Ticket status",
]

HEADER_FONT = Font(bold=True)
HEADER_FILL = PatternFill("solid", fgColor="DDEBF7")
WRAP_TOP = Alignment(wrap_text=True, vertical="top")


def _month_bounds(year_month: str) -> tuple[pd.Timestamp, pd.Timestamp]:
    start = pd.Timestamp(f"{year_month}-01", tz="UTC")
    return start, start + pd.offsets.MonthBegin(1)


def _clean_value(value):
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(value, pd.Timestamp):
        if value.tzinfo is not None:
            value = value.tz_convert("UTC").tz_localize(None)
        return value.to_pydatetime()
    if isinstance(value, dt.datetime):
        if value.tzinfo is not None:
            value = value.astimezone(dt.timezone.utc).replace(tzinfo=None)
        return value
    if isinstance(value, str):
        if value == "":
            return None
        return ILLEGAL_CHARACTERS_RE.sub("", value)[:MAX_CELL_LEN]
    if hasattr(value, "item"):
        return value.item()
    return value


def _width_cap(header: str) -> int:
    if header == "Nội dung":
        return 80
    if "Tiêu đề" in header:
        return 60
    return 40


def _write_sheet(wb, title: str, table_name: str, headers: list[str], rows: list[list]):
    ws = wb.create_sheet(title=title)
    widths = [max(10, len(str(h)) + 2) for h in headers]
    for col, header in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL

    for r_idx, row in enumerate(rows, start=2):
        for c_idx, raw in enumerate(row, start=1):
            value = _clean_value(raw)
            cell = ws.cell(row=r_idx, column=c_idx)
            if value is not None:
                cell.value = value
                if isinstance(value, str) and value[:1] in CSV_FORMULA_PREFIXES:
                    cell.data_type = "s"
                if isinstance(value, dt.datetime):
                    cell.number_format = "yyyy-mm-dd hh:mm"
                cap = _width_cap(headers[c_idx - 1])
                widths[c_idx - 1] = max(widths[c_idx - 1], min(len(str(value)) + 2, cap))
            cell.alignment = WRAP_TOP

    for idx, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(idx)].width = width
    ws.freeze_panes = "A2"

    last_col = get_column_letter(len(headers))
    if rows:
        table = Table(displayName=table_name, ref=f"A1:{last_col}{len(rows) + 1}")
        table.tableStyleInfo = TableStyleInfo(
            name="TableStyleMedium9", showFirstColumn=False, showLastColumn=False,
            showRowStripes=True, showColumnStripes=False,
        )
        ws.add_table(table)
    else:
        ws.auto_filter.ref = f"A1:{last_col}1"
    return ws


def _table_tickets(report: dict) -> list[list]:
    frames = report.get("frames") or {}
    tickets = frames.get("tickets")
    if tickets is None or tickets.empty:
        return []
    month_keys = set(report.get("month_keys") or set())
    df = tickets[tickets["key"].isin(month_keys)].sort_values("key")

    comments = frames.get("ticket_comments")
    if comments is None or comments.empty:
        comment_counts, severe_counts = {}, {}
    else:
        comment_counts = comments.groupby("ticket_key").size().to_dict()
        severe = comments[comments["label"].isin(["blocker", "major"])]
        severe_counts = severe.groupby("ticket_key").size().to_dict()

    links = report.get("links")
    if links is None or links.empty:
        link_counts = {}
    else:
        link_counts = links.groupby("ticket_key").size().to_dict()

    rows = []
    for _, t in df.iterrows():
        created = t.get("created")
        closed = t.get("closed")
        lead = None
        if pd.notna(created) and pd.notna(closed):
            lead = round((closed - created).total_seconds() / 86400, 2)
        score = t.get("difficulty_score")
        score = round(float(score), 2) if pd.notna(score) else None
        key = t["key"]
        rows.append([
            key, t.get("source"), t.get("type"), t.get("title"),
            t.get("status"), t.get("priority"), t.get("points"),
            created, t.get("updated"), closed, lead,
            t.get("difficulty_level"), score,
            int(comment_counts.get(key, 0)), int(severe_counts.get(key, 0)),
            int(link_counts.get(key, 0)),
        ])
    return rows


def _active_rows(report: dict) -> list[list]:
    frames = report.get("frames") or {}
    tickets = frames.get("tickets")
    if tickets is None or tickets.empty:
        return []
    months = [t["month"] for t in report.get("trend") or [] if t.get("month")]
    keys_by_month = report.get("month_keys_by_month") or {}

    comments = frames.get("ticket_comments")
    if comments is None or comments.empty:
        comments = pd.DataFrame(columns=["ticket_key", "created"])

    links = report.get("links")
    prs = frames.get("prs")
    joined = None
    if links is not None and not links.empty and prs is not None and not prs.empty:
        joined = links.merge(
            prs[["source", "repo", "number", "created", "merged_at"]],
            left_on=["pr_source", "repo", "number"],
            right_on=["source", "repo", "number"],
            how="inner",
        )

    ordered = tickets.sort_values("key")
    rows = []
    for ym in months:
        start, end = _month_bounds(ym)
        month_set = set(keys_by_month.get(ym, set()))

        if comments.empty:
            comment_counts = {}
        else:
            c_created = comments["created"]
            in_month = c_created.notna() & (c_created >= start) & (c_created < end)
            comment_counts = comments[in_month].groupby("ticket_key").size().to_dict()

        pr_sets: dict[str, set] = {}
        if joined is not None and not joined.empty:
            created = joined["created"]
            merged = joined["merged_at"]
            active = ((created >= start) & (created < end)) | ((merged >= start) & (merged < end))
            for _, r in joined[active].iterrows():
                pr_sets.setdefault(r["ticket_key"], set()).add(
                    (r["pr_source"], r["repo"], r["number"])
                )

        for _, t in ordered.iterrows():
            key = t["key"]
            created = t.get("created")
            closed = t.get("closed")
            active = (
                key in month_set
                or (pd.notna(created) and start <= created < end)
                or (pd.notna(closed) and start <= closed < end)
                or key in comment_counts
                or key in pr_sets
            )
            if not active:
                continue
            rows.append([
                ym, key, t.get("title"), t.get("status"), closed,
                int(comment_counts.get(key, 0)), len(pr_sets.get(key, ())),
            ])
    return rows


def _comment_log_rows(report: dict) -> list[list]:
    frames = report.get("frames") or {}
    comments = frames.get("ticket_comments")
    if comments is None or comments.empty:
        return []
    month_keys = set(report.get("month_keys") or set())
    df = comments[comments["ticket_key"].isin(month_keys)].sort_values(
        ["ticket_key", "created"], kind="stable",
    )
    return [
        [r["ticket_key"], r["source"], r["created"], r["body"]]
        for _, r in df.iterrows()
    ]


def _pr_ticket_rows(report: dict) -> list[list]:
    frames = report.get("frames") or {}
    prs = frames.get("prs")
    if prs is None or prs.empty:
        return []
    start, end = _month_bounds(report["month"])
    created = prs["created"]
    merged = prs["merged_at"]
    active = ((created >= start) & (created < end)) | ((merged >= start) & (merged < end))

    tickets = frames.get("tickets")
    lookup = {}
    if tickets is not None and not tickets.empty:
        for _, t in tickets.iterrows():
            lookup[t["key"]] = (t.get("title"), t.get("status"))

    rows = []
    for _, pr in prs[active].iterrows():
        raw_keys = pr.get("ticket_keys")
        keys = sorted({k for k in raw_keys if k}) if isinstance(raw_keys, (list, tuple, set)) else []
        entries = [(key, *lookup.get(key, (None, None))) for key in keys] or [(None, None, None)]
        number = pr.get("number")
        number = int(number) if pd.notna(number) else None
        for key, t_title, t_status in entries:
            rows.append([
                pr.get("source"), pr.get("repo"), number, pr.get("title"),
                pr.get("state"), pr.get("created"), pr.get("merged_at"),
                key, t_title, t_status,
            ])
    rows.sort(key=lambda r: (
        str(r[0] or ""), str(r[1] or ""), r[2] if r[2] is not None else 0, str(r[7] or ""),
    ))
    return rows


def write_excel_report(report: dict, out_dir="reports", filename: str | None = None) -> Path:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    name = filename or f"{report['team']}-{report['month']}.xlsx"
    path = out / name

    wb = Workbook()
    wb.remove(wb.active)
    _write_sheet(wb, "1 Ticket", "Table1Ticket", HEADERS_TICKET, _table_tickets(report))
    _write_sheet(
        wb, "2 Ticket theo tháng", "Table2TicketByMonth", HEADERS_ACTIVE, _active_rows(report),
    )
    _write_sheet(
        wb, "3 Nhật ký comment", "Table3CommentLog", HEADERS_LOG, _comment_log_rows(report),
    )
    _write_sheet(
        wb, "4 PR x Ticket", "Table4PRTicket", HEADERS_PR, _pr_ticket_rows(report),
    )
    wb.save(path)
    return path
