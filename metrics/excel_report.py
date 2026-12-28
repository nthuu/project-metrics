import datetime as dt
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.utils.cell import range_boundaries
from openpyxl.worksheet.table import Table, TableStyleInfo

from metrics.classify import LABELS, PHASES, PHASE_UNKNOWN
from metrics.normalize import CSV_FORMULA_PREFIXES

MAX_CELL_LEN = 32767

HEADERS_TICKET = [
    "Key", "Nguồn", "Loại", "Tiêu đề", "Status", "Priority", "Points",
    "Tạo lúc (UTC)", "Cập nhật lúc (UTC)", "Đóng lúc (UTC)", "Lead time (ngày)",
    "Độ khó", "Điểm độ khó", "Số comment", "Comment blocker/major", "Số PR liên kết",
]
HEADERS_MONTHLY = [
    "Tháng", "Ticket trong danh sách", "Ticket đóng", "Tỷ lệ hoàn thành",
    "Ticket đóng / người", "PR mở", "PR merge", "PR merge / người",
    "Merge PR trung vị (giờ)", "Review đầu tiên trung vị (giờ)",
    "Lead time ticket trung vị (ngày)", "Ticket đến PR merge trung vị (ngày)",
    "Comment blocker", "Comment major", "Tỷ lệ blocker/major", "Tổng comment",
    "Comment lặp lại", "Số nhóm lặp lại",
]
HEADERS_REPEATED_BASE = ["Nội dung", "Nhãn nội dung", "Tổng", "Trên PR", "Trên ticket"]
HEADERS_ACTIVE = [
    "Tháng", "Key", "Tiêu đề", "Status", "Đóng lúc (UTC)",
    "Số comment trong tháng", "Số PR trong tháng",
]
HEADERS_PR = [
    "Nguồn", "Repo", "Số PR", "Tiêu đề", "Trạng thái", "Tạo lúc (UTC)",
    "Merge lúc (UTC)", "Ticket key", "Ticket tiêu đề", "Ticket status",
]
HEADERS_COMMENT = [
    "Nguồn", "Loại", "Nơi", "Ngày giờ (UTC)", "Nhãn nội dung", "Phase", "Nội dung",
]
HEADERS_CROSSTAB = [
    "Nhãn nội dung", *PHASES, PHASE_UNKNOWN, "Tổng",
]

HEADER_FONT = Font(bold=True)
HEADER_FILL = PatternFill("solid", fgColor="DDEBF7")
WRAP_TOP = Alignment(wrap_text=True, vertical="top")


def _month_bounds(year_month: str) -> tuple[pd.Timestamp, pd.Timestamp]:
    start = pd.Timestamp(f"{year_month}-01", tz="UTC")
    return start, start + pd.offsets.MonthBegin(1)


def _period_bounds(report: dict) -> tuple[pd.Timestamp, pd.Timestamp]:
    start, _ = _month_bounds(report["from_month"])
    _, end = _month_bounds(report["to_month"])
    return start, end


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


def _set_text_cell(cell, value) -> None:
    cleaned = _clean_value(value)
    if cleaned is not None:
        cell.value = cleaned
        if isinstance(cleaned, str) and cleaned[:1] in CSV_FORMULA_PREFIXES:
            cell.data_type = "s"


def _write_table(ws, headers: list[str], rows: list[list], header_row: int,
                 start_col: int = 1, table_name: str | None = None,
                 make_table: bool = True, number_formats: dict[int, str] | None = None,
                 apply_widths: bool = True, header_wrap: bool = False) -> int:
    """Write a header + rows at (header_row, start_col); return next free row."""
    widths = [max(10, len(str(h)) + 2) for h in headers]
    for offset, header in enumerate(headers):
        cell = ws.cell(row=header_row, column=start_col + offset, value=header)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        if header_wrap:
            cell.alignment = Alignment(wrap_text=True, vertical="top")

    for r_idx, row in enumerate(rows, start=header_row + 1):
        for c_off, raw in enumerate(row):
            value = _clean_value(raw)
            cell = ws.cell(row=r_idx, column=start_col + c_off)
            if value is not None:
                cell.value = value
                if isinstance(value, str) and value[:1] in CSV_FORMULA_PREFIXES:
                    cell.data_type = "s"
                if isinstance(value, dt.datetime):
                    cell.number_format = "yyyy-mm-dd hh:mm"
                elif number_formats and c_off in number_formats:
                    cell.number_format = number_formats[c_off]
                cap = _width_cap(headers[c_off])
                widths[c_off] = max(widths[c_off], min(len(str(value)) + 2, cap))
            elif number_formats and c_off in number_formats:
                cell.number_format = number_formats[c_off]
            cell.alignment = WRAP_TOP

    if apply_widths:
        for offset, width in enumerate(widths):
            ws.column_dimensions[get_column_letter(start_col + offset)].width = width

    first_col = get_column_letter(start_col)
    last_col = get_column_letter(start_col + len(headers) - 1)
    last_row = header_row + len(rows)
    if rows and make_table and table_name:
        table = Table(displayName=table_name, ref=f"{first_col}{header_row}:{last_col}{last_row}")
        table.tableStyleInfo = TableStyleInfo(
            name="TableStyleMedium9", showFirstColumn=False, showLastColumn=False,
            showRowStripes=True, showColumnStripes=False,
        )
        ws.add_table(table)
    else:
        ws.auto_filter.ref = f"{first_col}{header_row}:{last_col}{last_row}"
    return last_row + 1


def _write_sheet(wb, title: str, table_name: str, headers: list[str], rows: list[list],
                 make_table: bool = True):
    ws = wb.create_sheet(title=title)
    _write_table(ws, headers, rows, header_row=1, table_name=table_name,
                 make_table=make_table)
    ws.freeze_panes = "A2"
    return ws


def _monthly_rows(report: dict) -> list[list]:
    repeated = (report.get("repeated_by_month") or {}).get("by_month") or {}
    rows = []
    for t in report.get("trend") or []:
        ym = t.get("month")
        pr = t.get("pr") or {}
        com = t.get("comments") or {}
        tic = t.get("tickets") or {}
        counts = com.get("counts") or {}
        rep = repeated.get(ym) or {}
        rows.append([
            ym,
            tic.get("in_list"),
            tic.get("closed_in_month"),
            tic.get("completion_rate"),
            tic.get("closed_per_member"),
            pr.get("opened"),
            pr.get("merged"),
            pr.get("merged_per_member"),
            pr.get("median_merge_hours"),
            pr.get("median_first_review_hours"),
            tic.get("median_lead_days"),
            tic.get("median_ticket_to_merge_days"),
            counts.get("blocker", 0),
            counts.get("major", 0),
            com.get("blocker_major_ratio"),
            com.get("total"),
            rep.get("comment_count", 0),
            rep.get("group_count", 0),
        ])
    return rows


def _repeated_months(report: dict) -> list[str]:
    repeated = report.get("repeated_by_month") or {}
    months = repeated.get("months")
    if months is None:
        months = [t["month"] for t in report.get("trend") or []]
    return list(months)


def _repeated_headers(report: dict) -> list[str]:
    return [*HEADERS_REPEATED_BASE, *_repeated_months(report)]


def _repeated_rows(report: dict) -> list[list]:
    repeated = report.get("repeated_by_month") or {}
    months = _repeated_months(report)
    rows = []
    for item in repeated.get("items") or []:
        by = item.get("by_month") or {}
        rows.append([
            item.get("body"), item.get("label"), item.get("count"),
            item.get("pr_count"), item.get("ticket_count"),
            *[by.get(ym, 0) for ym in months],
        ])
    return rows


NOTE_MORE_REPEATED = (
    "Chỉ hiển thị 10 nhóm lặp lại nhiều nhất; tổng số nhóm lặp lại trong "
    "từng tháng xem cột 'Số nhóm lặp lại'."
)


def _combo_chart(ws, title: str, bar_cols: tuple[int, int], line_col: int,
                 header_row: int, max_row: int, cats,
                 bar_axis_title: str | None = None,
                 line_axis_title: str | None = None,
                 line_num_fmt: str | None = None,
                 secondary: bool = True) -> BarChart:
    bar = BarChart()
    bar.title = title
    bar.add_data(
        Reference(ws, min_col=bar_cols[0], max_col=bar_cols[1],
                  min_row=header_row, max_row=max_row),
        titles_from_data=True,
    )
    bar.set_categories(cats)
    if bar_axis_title:
        bar.y_axis.title = bar_axis_title
    line = LineChart()
    line.add_data(
        Reference(ws, min_col=line_col, min_row=header_row, max_row=max_row),
        titles_from_data=True,
    )
    if secondary:
        line.y_axis.axId = 200
        line.y_axis.crosses = "max"
        line.y_axis.majorGridlines = None
        if line_axis_title:
            line.y_axis.title = line_axis_title
        if line_num_fmt:
            line.y_axis.numFmt = line_num_fmt
    bar += line
    return bar


def _add_dashboard_charts(ws) -> None:
    _, header_row, _, max_row = range_boundaries(ws.tables["Table1Monthly"].ref)
    cats = Reference(ws, min_col=1, min_row=header_row + 1, max_row=max_row)

    ticket_chart = _combo_chart(
        ws, "Ticket theo tháng", (2, 3), 4, header_row, max_row, cats,
        bar_axis_title="Ticket", line_axis_title="% hoàn thành", line_num_fmt="0%",
    )

    pr_chart = _combo_chart(
        ws, "PR theo tháng", (6, 7), 9, header_row, max_row, cats,
        bar_axis_title="PR", line_axis_title="Giờ",
    )

    time_chart = LineChart()
    time_chart.title = "Thời gian xử lý trung vị theo tháng"
    time_chart.add_data(
        Reference(ws, min_col=11, max_col=12, min_row=header_row, max_row=max_row),
        titles_from_data=True,
    )
    time_chart.set_categories(cats)
    time_chart.y_axis.title = "Ngày"

    blocker_chart = BarChart()
    blocker_chart.title = "Comment blocker/major theo tháng"
    blocker_chart.type = "col"
    blocker_chart.grouping = "stacked"
    blocker_chart.overlap = 100
    blocker_chart.add_data(
        Reference(ws, min_col=13, max_col=14, min_row=header_row, max_row=max_row),
        titles_from_data=True,
    )
    blocker_chart.set_categories(cats)
    blocker_chart.y_axis.title = "Comment"
    if len(blocker_chart.series) >= 2:
        blocker_chart.series[0].graphicalProperties.solidFill = "C0392B"
        blocker_chart.series[1].graphicalProperties.solidFill = "E67E22"

    repeated_chart = _combo_chart(
        ws, "Comment lặp lại theo tháng", (17, 17), 18, header_row, max_row, cats,
        bar_axis_title="Số lượng", secondary=False,
    )

    charts = [
        ("A4", ticket_chart),
        ("H4", pr_chart),
        ("A20", time_chart),
        ("H20", blocker_chart),
        ("A36", repeated_chart),
    ]
    for anchor, chart in charts:
        chart.width = 14.5
        chart.height = 8.5
        ws.add_chart(chart, anchor)


def _write_dashboard(wb, report: dict):
    ws = wb.create_sheet(title="1 Tổng quan")
    team = report.get("team") or ""
    from_month = report.get("from_month") or report.get("month") or ""
    to_month = report.get("to_month") or from_month
    period = f"Tháng {from_month}" if from_month == to_month else f"Kỳ {from_month} – {to_month}"
    title_cell = ws.cell(row=1, column=1)
    _set_text_cell(title_cell, f"Tổng quan team {team} — {period}")
    title_cell.font = Font(bold=True, size=14)

    trend_months = [t["month"] for t in report.get("trend") or []]
    if from_month == to_month and len(trend_months) > 1:
        note_cell = ws.cell(row=2, column=1)
        _set_text_cell(
            note_cell,
            f"Cửa sổ xu hướng: {trend_months[0]} – {trend_months[-1]} "
            f"({len(trend_months)} tháng)",
        )
        note_cell.font = Font(italic=True, color="808080")

    monthly_heading_row = 54
    monthly_heading = ws.cell(row=monthly_heading_row, column=1)
    _set_text_cell(monthly_heading, "Bảng số liệu theo tháng")
    monthly_heading.font = Font(bold=True, size=12)

    monthly_header_row = monthly_heading_row + 1
    next_row = _write_table(
        ws, HEADERS_MONTHLY, _monthly_rows(report), header_row=monthly_header_row,
        table_name="Table1Monthly", number_formats={3: "0.0%", 14: "0.0%"},
        apply_widths=False, header_wrap=True,
    )

    repeated_heading_row = next_row + 1
    repeated_heading = ws.cell(row=repeated_heading_row, column=1)
    _set_text_cell(repeated_heading, "Top 10 comment lặp lại theo tháng")
    repeated_heading.font = Font(bold=True, size=12)

    repeated_header_row = repeated_heading_row + 1
    repeated_headers = _repeated_headers(report)
    repeated_rows = _repeated_rows(report)
    next_row = _write_table(
        ws, repeated_headers, repeated_rows, header_row=repeated_header_row,
        table_name="Table1Repeated", apply_widths=False, header_wrap=True,
    )
    group_count = (report.get("repeated_by_month") or {}).get("group_count", 0)
    if group_count > 10:
        note_cell = ws.cell(row=next_row, column=1)
        _set_text_cell(note_cell, NOTE_MORE_REPEATED)
        note_cell.font = Font(italic=True, color="808080")

    max_cols = max(len(HEADERS_MONTHLY), len(repeated_headers))
    for idx in range(1, max_cols + 1):
        ws.column_dimensions[get_column_letter(idx)].width = 16
    ws.row_dimensions[monthly_header_row].height = 45
    ws.row_dimensions[repeated_header_row].height = 30
    _add_dashboard_charts(ws)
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


def _pr_ticket_rows(report: dict) -> list[list]:
    frames = report.get("frames") or {}
    prs = frames.get("prs")
    if prs is None or prs.empty:
        return []
    start, end = _period_bounds(report)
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


def _month_comment_items(report: dict) -> list[dict]:
    frames = report.get("frames") or {}
    start, end = _period_bounds(report)
    items = []

    pr_comments = frames.get("pr_comments")
    if pr_comments is not None and not pr_comments.empty:
        created = pr_comments["created"]
        mask = (
            pr_comments["label"].notna()
            & created.notna()
            & (created >= start)
            & (created < end)
        )
        for _, r in pr_comments[mask].iterrows():
            number = r.get("pr_number")
            number = int(number) if pd.notna(number) else ""
            items.append({
                "source": r.get("source"),
                "kind": r.get("kind"),
                "place": f"{r.get('repo')}#{number}",
                "created": r.get("created"),
                "label": r.get("label"),
                "phase": r.get("phase"),
                "body": r.get("body"),
            })

    ticket_comments = frames.get("ticket_comments")
    if ticket_comments is not None and not ticket_comments.empty:
        created = ticket_comments["created"]
        mask = (
            ticket_comments["label"].notna()
            & created.notna()
            & (created >= start)
            & (created < end)
        )
        for _, r in ticket_comments[mask].iterrows():
            items.append({
                "source": r.get("source"),
                "kind": "ticket_comment",
                "place": r.get("ticket_key"),
                "created": r.get("created"),
                "label": r.get("label"),
                "phase": r.get("phase"),
                "body": r.get("body"),
            })

    items.sort(key=lambda c: (
        str(c["source"] or ""), str(c["place"] or ""), str(c["kind"] or ""),
    ))
    items.sort(key=lambda c: c["created"], reverse=True)
    return items


def _comment_rows(report: dict) -> list[list]:
    return [
        [c["source"], c["kind"], c["place"], c["created"], c["label"], c["phase"], c["body"]]
        for c in _month_comment_items(report)
    ]


def _crosstab_rows(comment_rows: list[list]) -> list[list]:
    phases = [*PHASES, PHASE_UNKNOWN]
    counts = {label: {phase: 0 for phase in phases} for label in LABELS}
    for row in comment_rows:
        label, phase = row[4], row[5]
        if label in counts and phase in counts[label]:
            counts[label][phase] += 1
    rows = []
    col_totals = {phase: 0 for phase in phases}
    grand = 0
    for label in LABELS:
        values = [counts[label][phase] for phase in phases]
        total = sum(values)
        rows.append([label, *values, total])
        for phase in phases:
            col_totals[phase] += counts[label][phase]
        grand += total
    rows.append(["Tổng", *[col_totals[phase] for phase in phases], grand])
    return rows


def write_excel_report(report: dict, out_dir="reports", filename: str | None = None) -> Path:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    suffix = report["from_month"] if report["from_month"] == report["to_month"] else f"{report['from_month']}_{report['to_month']}"
    name = filename or f"{report['team']}-{suffix}.xlsx"
    path = out / name

    wb = Workbook()
    wb.remove(wb.active)
    _write_dashboard(wb, report)
    _write_sheet(wb, "2 Ticket", "Table2Ticket", HEADERS_TICKET, _table_tickets(report))
    _write_sheet(
        wb, "3 Ticket theo tháng", "Table3TicketByMonth", HEADERS_ACTIVE, _active_rows(report),
    )
    _write_sheet(
        wb, "4 PR x Ticket", "Table4PRTicket", HEADERS_PR, _pr_ticket_rows(report),
    )
    comment_rows = _comment_rows(report)
    _write_sheet(wb, "5 Comment", "Table5Comments", HEADERS_COMMENT, comment_rows)
    _write_sheet(
        wb, "6 Phân loại comment", "Table6CommentClass", HEADERS_CROSSTAB,
        _crosstab_rows(comment_rows), make_table=bool(comment_rows),
    )
    wb.save(path)
    return path
