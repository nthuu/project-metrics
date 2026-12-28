import datetime as dt
import html
import json
import math
from pathlib import Path

import pandas as pd

from metrics.classify import LABELS
from metrics.difficulty import DIFFICULTY_HIGH, DIFFICULTY_LOW
from metrics.report import OPEN_LONG_DAYS

DASH = "—"
SEVERE = {"blocker", "major"}

EN = {
    "meta.report": "Team quality report",
    "meta.month": "Month {month}",
    "meta.period": "Period {from} – {to}",
    "meta.created": "Generated {date}",
    "standfirst": (
        "Aggregated per team, not a performance review of individuals. Comment labels "
        "and ticket difficulty come from keyword and scoring heuristics — check them "
        "with the team in the retro."
    ),
    "hero.cap": "Ticket completion rate this period",
    "hero.detail": "{closed}/{total} tickets from the period's list closed",
    "sig.closed": "Tickets closed per member",
    "sig.merged": "PRs merged per member",
    "sig.blocker": "Blocker/major comment share",
    "sig.linked": "PRs linked to a ticket",
    "rail.title": "In this report",
    "nav.toc": "Contents",
    "nav.overview": "Overview",
    "nav.pr": "PR flow",
    "nav.comments": "Comment quality",
    "nav.repeated": "Repeats",
    "sec.repeated": "Repeated comments",
    "repeated.lead": (
        "{total} comments across {groups} recurring groups this period "
        "(same text, case-insensitive)."
    ),
    "repeated.empty": "No repeated comments this period.",
    "repeated.sources": "{pr} on PRs, {ticket} on tickets",
    "nav.tickets": "Tickets",
    "nav.trend": "Trend",
    "nav.retro": "Retro topics",
    "nav.detail": "Details",
    "sec.overview": "Overview",
    "ov.in_list": "Tickets in the period's list",
    "ov.closed": "Tickets closed this period",
    "ov.pr_opened": "PRs opened this period",
    "ov.pr_merged": "PRs merged this period",
    "col.metric": "Metric",
    "col.value": "Value",
    "sec.pr": "PR flow",
    "pr.merge": "Median PR merge time (hours)",
    "pr.first_review": "Median time to first review (hours)",
    "pr.comments": "Median comments per PR",
    "pr.size": "Median PR size (lines)",
    "sec.comments": "Comment quality",
    "comments.meta": (
        "Blocker/major share is {bm}; unclassified {un} across {total} comments."
    ),
    "examples.title": "Comment examples, authors hidden",
    "sec.tickets": "Tickets",
    "tickets.completion": "Completion rate",
    "tickets.closed_per_member": "Tickets closed per member",
    "tickets.lead": "Median lead time (days)",
    "tickets.open_long": "Tickets open over {days} days",
    "tickets.blocker": "Tickets with blocker/major comments",
    "tickets.linked_prs": "Median linked PRs per ticket",
    "tickets.to_merge": "Median ticket-to-PR-merge time (days)",
    "tickets.difficulty_title": "Difficulty distribution",
    "tickets.thresholds": (
        "Difficulty thresholds: low < {low}, medium < {high}, high \u2265 {high}."
    ),
    "tickets.breakdown_title": "Difficulty score components, average",
    "diff.points": "Estimate points",
    "diff.comments": "Ticket comments",
    "diff.lines": "Changed lines",
    "diff.files": "Changed files",
    "diff.days": "Days open",
    "col.component": "Difficulty component",
    "col.avg": "Average score",
    "tickets.type_title": "By issue type",
    "col.type": "Type",
    "col.ticket_count": "Tickets",
    "tickets.status_title": "By status",
    "col.status": "Status",
    "sec.trend": "Trend over {n} months",
    "trend.fig_bm": "Blocker/major comment share by month",
    "trend.fig_merge": "Median PR merge time (hours)",
    "col.month": "Month",
    "col.completion": "Completion rate",
    "col.bm": "Blocker/major",
    "col.unclassified": "Unclassified",
    "col.merge_hours": "Median merge (hours)",
    "sec.retro": "Points for retro",
    "retro.empty": "No automatic highlights this period.",
    "retro.note": (
        "Figures come from keyword and rule heuristics. Check them with the team "
        "before drawing conclusions."
    ),
    "sec.detail": "Details",
    "col.key": "Key",
    "col.difficulty": "Difficulty",
    "col.score": "Score",
    "col.closed_at": "Closed at",
    "col.points": "Points",
    "col.repo": "Repo",
    "col.number": "Number",
    "col.title": "Title",
    "col.state": "State",
    "col.created_at": "Created at",
    "col.merged_at": "Merged at",
    "col.tickets": "Tickets",
    "empty": "No data yet",
    "filter.placeholder": "Filter table...",
    "filter.aria": "Filter table",
    "filter.clear": "Clear filter",
    "filter.empty": "No matching rows",
    "filter.region": "Scrollable table",
    "detail.tickets_caption": "Ticket details",
    "detail.pr_caption": "PR details",
    "chart.comments.aria": "Comment label distribution: {data}",
    "chart.difficulty.aria": "Ticket difficulty distribution: {data}",
    "chart.trend.bm.aria": "Monthly blocker/major comment share: {data}",
    "chart.trend.merge.aria": "Monthly median PR merge time in hours: {data}",
    "chart.scroll.aria": "Scrollable chart",
    "chart.hint": "Scroll sideways to see the full chart",
    "theme.group": "Theme",
    "theme.light": "Light",
    "theme.dark": "Dark",
}

RETRO_EN = {
    "Tỷ lệ hoàn thành ticket trong kỳ dưới 80%.":
        "Ticket completion rate this period is below 80%.",
    "Nhiều comment chưa phân loại (>30%) — nên bổ sung từ khóa.":
        "Many comments are unclassified (>30%) — consider adding keywords.",
    "Tỷ lệ comment blocker/major tăng so với tháng trước.":
        "Blocker/major comment share went up from last month.",
    "Thời gian merge PR trung vị tăng so với tháng trước.":
        "Median PR merge time went up from last month.",
}

COMPONENT_LABELS = {
    "diff_points": ("diff.points", "Điểm ước lượng"),
    "diff_comments": ("diff.comments", "Thảo luận ticket"),
    "diff_lines": ("diff.lines", "Dòng thay đổi"),
    "diff_files": ("diff.files", "File thay đổi"),
    "diff_days": ("diff.days", "Ngày mở ticket"),
}


def _esc(v) -> str:
    return html.escape("" if v is None else str(v), quote=True)


def _t(key: str, vi: str, **vals) -> str:
    attrs = f' data-i18n="{key}"'
    if vals:
        attrs += f' data-vals="{_esc(json.dumps(vals, ensure_ascii=False))}"'
    return f"<span{attrs}>{_esc(vi)}</span>"


def _is_missing(v) -> bool:
    if v is None:
        return True
    try:
        return bool(pd.isna(v))
    except (TypeError, ValueError):
        return False


def _pct(v) -> str:
    if _is_missing(v):
        return DASH
    return f"{_fmt(float(v) * 100, 1)}%"


def _fmt(v, digits: int = 2) -> str:
    if _is_missing(v):
        return DASH
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        if math.isnan(v):
            return DASH
        s = f"{v:.{digits}f}"
        if "." in s:
            s = s.rstrip("0").rstrip(".")
        return s
    return str(v)


def _cell(v) -> str:
    if _is_missing(v):
        return DASH
    if isinstance(v, (list, tuple, set)):
        return _esc(", ".join(str(x) for x in v)) if v else DASH
    if isinstance(v, (bool, int, float)):
        return _esc(_fmt(v))
    if isinstance(v, pd.Timestamp):
        return _esc(str(v)[:16])
    return _esc(v)


def _label(v) -> str:
    if isinstance(v, tuple):
        if len(v) == 3:
            return _t(v[0], v[1], **v[2])
        if len(v) == 2:
            return _t(v[0], v[1])
    return _cell(v)


def _table(headers: list, rows: list[list], css_class: str = "") -> str:
    head = "".join(f'<th scope="col">{_label(h)}</th>' for h in headers)
    if not rows:
        body = (
            f'<tr><td colspan="{len(headers)}" class="empty">'
            f'{_t("empty", "Chưa có dữ liệu")}</td></tr>'
        )
    else:
        body = "".join(
            "<tr>" + "".join(f"<td>{_label(c)}</td>" for c in row) + "</tr>"
            for row in rows
        )
    cls = f' class="{css_class}"' if css_class else ""
    return f"<table{cls}><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def _filtered_table(headers: list, rows: list[list], caption: tuple[str, str]) -> str:
    table = _table(headers, rows, "filter-table")
    table = table.replace(
        '<table class="filter-table">',
        '<table class="filter-table">'
        f'<caption class="sr-only">{_t(caption[0], caption[1])}</caption>',
        1,
    )
    empty = (
        f'<tr class="filter-empty" hidden><td colspan="{len(headers)}" class="empty">'
        f'{_t("filter.empty", "Không có dòng khớp")}</td></tr>'
    )
    table = table.replace("</tbody>", empty + "</tbody>", 1)
    return (
        '<div class="filter-bar">'
        '<input class="table-filter" type="search" placeholder="Lọc bảng..." '
        'aria-label="Lọc bảng" data-i18n-placeholder="filter.placeholder" '
        'data-i18n-aria="filter.aria">'
        '<button type="button" class="filter-clear" aria-label="Xoá lọc" '
        'data-i18n-aria="filter.clear" hidden>×</button>'
        '</div>'
        '<div class="table-scroll" tabindex="0" role="region" '
        'aria-label="Bảng dữ liệu có thể cuộn ngang" data-i18n-aria="filter.region">'
        f"{table}</div>"
    )


def _ledger(rows: list[list]) -> str:
    return _table([("col.metric", "Chỉ số"), ("col.value", "Giá trị")], rows, "ledger")


def _chart_aria_attrs(aria, data_summary: str) -> str:
    if not aria:
        return ""
    key, vi_tpl = aria
    vals = _esc(json.dumps({"data": data_summary}, ensure_ascii=False))
    return (
        f' aria-label="{_esc(vi_tpl.replace("{data}", data_summary))}"'
        f' data-i18n-aria="{_esc(key)}" data-vals="{vals}"'
    )


def _chart_block(inner: str, width: int, height: int, aria, data_summary: str) -> str:
    svg_attrs = _chart_aria_attrs(aria, data_summary)
    return (
        f'<p class="chart-hint">{_t("chart.hint", "Kéo ngang để xem đủ biểu đồ")}</p>'
        '<div class="chart-scroll" tabindex="0" role="region" '
        'aria-label="Biểu đồ có thể cuộn ngang" data-i18n-aria="chart.scroll.aria">'
        f'<svg viewBox="0 0 {width} {height}" width="{width}" '
        f'height="{height}" role="img"{svg_attrs} class="chart">{inner}</svg></div>'
    )


def _svg_bar(items: dict[str, float], highlight: set[str] | None = None,
             label_w: int = 150, bar_h: int = 18, gap: int = 11, width: int = 720,
             aria=None) -> str:
    highlight = highlight or set()
    row_h = bar_h + gap
    height = len(items) * row_h + gap
    max_val = max([float(v or 0) for v in items.values()] + [0])
    bar_area = width - label_w - 80
    parts = [
        f'<line x1="{label_w}" y1="0" x2="{label_w}" y2="{height}" class="bar-lane"/>'
    ]
    for i, (label, value) in enumerate(items.items()):
        y = gap + i * row_h
        val = float(value or 0)
        w = 0 if max_val <= 0 else max(bar_area * val / max_val, 2) if val > 0 else 0
        tip = f"{label}: {_fmt(value)}"
        cls = "bar bar-alert" if label in highlight else "bar"
        parts.append(
            f'<text x="{label_w - 10}" y="{y + bar_h * 0.78}" text-anchor="end" '
            f'class="svg-label">{_esc(label)}</text>'
            f'<rect x="{label_w}" y="{y}" width="{w:.1f}" height="{bar_h}" rx="3" '
            f'class="{cls}"><title>{_esc(tip)}</title></rect>'
            f'<text x="{label_w + w + 8:.1f}" y="{y + bar_h * 0.78}" '
            f'class="svg-value">{_esc(_fmt(value))}</text>'
        )
    data_summary = ", ".join(f"{k} {_fmt(v)}" for k, v in items.items())
    return _chart_block("".join(parts), width, height, aria, data_summary)


def _svg_line(months: list[str], values: list, width: int = 720, height: int = 230,
              aria=None, percent: bool = False) -> str:
    if not months:
        return f'<p class="empty">{_t("empty", "Chưa có dữ liệu")}</p>'
    left, right, top, bottom = 48, 18, 16, 30
    plot_w = width - left - right
    plot_h = height - top - bottom
    nums = [float(v) if v is not None and not _is_missing(v) else None for v in values]
    if percent:
        nums = [v * 100 if v is not None else None for v in nums]
    known = [v for v in nums if v is not None]
    max_val = max(known) if known and max(known) > 0 else 1.0
    n = len(months)

    def fmt(v) -> str:
        return f"{_fmt(v)}{'%' if percent else ''}"

    def x_at(i: int) -> float:
        return left + (plot_w * i / (n - 1) if n > 1 else plot_w / 2)

    def y_at(v: float) -> float:
        return top + plot_h - plot_h * (v / max_val)

    parts = []
    for frac, y in ((1.0, top), (0.5, top + plot_h / 2), (0.0, top + plot_h)):
        parts.append(
            f'<line x1="{left}" y1="{y:.1f}" x2="{width - right}" y2="{y:.1f}" '
            f'class="{"axis" if frac == 0 else "grid-line"}"/>'
        )
        parts.append(
            f'<text x="{left - 8}" y="{y + 4:.1f}" text-anchor="end" '
            f'class="svg-label">{_esc(fmt(max_val * frac))}</text>'
        )
    segments, current = [], []
    for i, v in enumerate(nums):
        if v is None:
            if len(current) > 1:
                segments.append(current)
            current = []
        else:
            current.append((x_at(i), y_at(v)))
    if len(current) > 1:
        segments.append(current)
    for seg in segments:
        pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in seg)
        parts.append(f'<polyline points="{pts}" class="line"/>')
    for i, v in enumerate(nums):
        if v is not None:
            parts.append(
                f'<circle cx="{x_at(i):.1f}" cy="{y_at(v):.1f}" r="4" class="dot">'
                f"<title>{_esc(months[i])}: {_esc(fmt(v))}</title></circle>"
            )
    last = [(i, v) for i, v in enumerate(nums) if v is not None]
    if last:
        i, v = last[-1]
        ly = y_at(v) - 10 if y_at(v) - 10 > top + 4 else y_at(v) + 18
        parts.append(
            f'<text x="{x_at(i) + 6:.1f}" y="{ly:.1f}" text-anchor="end" '
            f'class="svg-value">{_esc(fmt(v))}</text>'
        )
    step = max(1, n // 6)
    for i, m in enumerate(months):
        if i % step == 0 or i == n - 1:
            last_tick = i == n - 1 and n > 1
            tx = width - right if last_tick else x_at(i)
            anchor = "end" if last_tick else "middle"
            parts.append(
                f'<text x="{tx:.1f}" y="{height - 8}" text-anchor="{anchor}" '
                f'class="svg-label">{_esc(m)}</text>'
            )
    data_summary = ", ".join(
        f"{m} {fmt(v) if v is not None else DASH}" for m, v in zip(months, nums)
    )
    return _chart_block("".join(parts), width, height, aria, data_summary)


def _frame_rows(df, columns: list[str]) -> list[list]:
    if df is None or df.empty:
        return []
    rows = []
    for _, row in df.iterrows():
        rows.append([row[c] if c in df.columns else None for c in columns])
    return rows


def _month_bounds(year_month: str) -> tuple[pd.Timestamp, pd.Timestamp]:
    start = pd.Timestamp(f"{year_month}-01", tz="UTC")
    return start, start + pd.offsets.MonthBegin(1)


def _render_html(report: dict) -> str:
    team = report.get("team", "")
    from_month = report.get("from_month") or report.get("month", "")
    to_month = report.get("to_month") or from_month
    single = from_month == to_month
    vi_period = f"Tháng {from_month}" if single else f"Kỳ {from_month} – {to_month}"
    en_period = f"Month {from_month}" if single else f"Period {from_month} – {to_month}"
    cur = report.get("current") or {}
    pr = cur.get("pr") or {}
    com = cur.get("comments") or {}
    tic = cur.get("tickets") or {}
    trend = report.get("trend") or []
    retro = report.get("retro") or []
    examples = report.get("examples") or {}
    repeated = report.get("repeated") or {}
    frames = report.get("frames") or {}

    ticket_frame = frames.get("tickets")
    month_keys = report.get("month_keys")
    if month_keys is not None and ticket_frame is not None and not ticket_frame.empty:
        ticket_frame = ticket_frame[ticket_frame["key"].isin(set(month_keys))]

    pr_frame = frames.get("prs")
    if pr_frame is not None and not pr_frame.empty:
        start, _ = _month_bounds(from_month)
        _, end = _month_bounds(to_month)
        created = pd.to_datetime(pr_frame["created"], utc=True)
        merged = pd.to_datetime(pr_frame["merged_at"], utc=True)
        pr_frame = pr_frame[
            ((created >= start) & (created < end)) | ((merged >= start) & (merged < end))
        ]

    ticket_rows = _frame_rows(
        ticket_frame,
        ["key", "type", "status", "points", "difficulty_level", "difficulty_score", "closed"],
    )
    pr_rows = _frame_rows(
        pr_frame,
        ["repo", "number", "title", "state", "created", "merged_at", "ticket_keys"],
    )

    counts = com.get("counts") or {label: 0 for label in LABELS}
    comment_chart = _svg_bar(
        {label: counts.get(label, 0) for label in LABELS}, highlight=SEVERE,
        aria=("chart.comments.aria", "Phân bố nhãn comment: {data}"),
    )
    difficulty_chart = _svg_bar(
        {k: (tic.get("difficulty_counts") or {}).get(k, 0) for k in ("low", "medium", "high")},
        aria=("chart.difficulty.aria", "Phân bố độ khó ticket: {data}"),
    )

    if examples:
        quote_items = "".join(
            f'<li class="quote quote-{_esc(label)}"><span class="quote-label">'
            f'{_esc(label)}</span><p class="quote-body">{_esc(body)}</p></li>'
            for label, bodies in examples.items()
            if bodies
            for body in bodies
        )
        examples_html = f'<ol class="quotes">{quote_items}</ol>'
    else:
        examples_html = f'<p class="empty">{_t("empty", "Chưa có dữ liệu")}</p>'

    rep_items = repeated.get("items") or []
    if rep_items:
        rep_lead_vi = (
            f"{repeated.get('comment_count', 0)} comment thuộc "
            f"{repeated.get('group_count', 0)} nhóm lặp lại trong kỳ này "
            "(cùng nội dung, không phân biệt hoa thường)."
        )
        rep_lead = _t(
            "repeated.lead", rep_lead_vi,
            total=repeated.get("comment_count", 0),
            groups=repeated.get("group_count", 0),
        )
        rep_rows = []
        for item in rep_items:
            pr_n = item.get("pr_count", 0)
            tk_n = item.get("ticket_count", 0)
            sources = _t(
                "repeated.sources", f"{pr_n} trên PR, {tk_n} trên ticket",
                pr=pr_n, ticket=tk_n,
            )
            rep_rows.append(
                '<li class="repeat repeat-' + _esc(item.get("label", "")) + '">'
                '<span class="repeat-count">×' + _esc(_fmt(item.get("count", 0))) + "</span>"
                '<div><p class="repeat-body">' + _esc(item.get("body", "")) + "</p>"
                '<p class="repeat-src"><span class="repeat-label">'
                + _esc(item.get("label", "")) + "</span>" + sources + "</p></div></li>"
            )
        repeated_html = (
            f'<p class="meta">{rep_lead}</p>'
            f'<ol class="repeats">{"".join(rep_rows)}</ol>'
        )
    else:
        repeated_html = (
            f'<p class="empty">{_t("repeated.empty", "Chưa có comment lặp lại trong kỳ này.")}</p>'
        )

    breakdown = tic.get("difficulty_breakdown") or {}
    trend_months = [t.get("month") for t in trend]
    trend_bm = [(t.get("comments") or {}).get("blocker_major_ratio") for t in trend]
    trend_merge = [(t.get("pr") or {}).get("median_merge_hours") for t in trend]

    retro_note = _t(
        "retro.note",
        "Số liệu tự động theo heuristic rule/keyword. Đối chiếu lại với team trước khi kết luận.",
    )
    if retro:
        retro_html = (
            '<div class="retro-note"><ul data-i18n-list="retro">'
            + "".join(f"<li>{_esc(line)}</li>" for line in retro)
            + "</ul>"
            + f'<p class="note">{retro_note}</p></div>'
        )
    else:
        retro_html = (
            '<div class="retro-note">'
            f'<p>{_t("retro.empty", "Không có điểm nổi bật tự động trong kỳ này.")}</p>'
            f'<p class="note">{retro_note}</p></div>'
        )

    generated = dt.date.today().isoformat()
    closed_in = tic.get("closed_in_month")
    in_list = tic.get("in_list")
    completion = tic.get("completion_rate")

    en_json = json.dumps(EN, ensure_ascii=False).replace("</", "<\\/")
    retro_json = json.dumps(RETRO_EN, ensure_ascii=False).replace("</", "<\\/")

    vi_created = f"Lập ngày {generated}"
    vi_hero = f"{_fmt(closed_in)}/{_fmt(in_list)} ticket trong danh sách kỳ đã đóng"
    vi_comments = (
        f"Tỷ lệ blocker/major là {_pct(com.get('blocker_major_ratio'))}; "
        f"chưa phân loại {_pct(com.get('unclassified_ratio'))} "
        f"trên tổng {_fmt(com.get('total', 0))} comment."
    )
    vi_thresholds = (
        f"Ngưỡng độ khó: low < {_fmt(DIFFICULTY_LOW)}, medium < {_fmt(DIFFICULTY_HIGH)}, "
        f"high \u2265 {_fmt(DIFFICULTY_HIGH)}."
    )
    vi_trend_title = f"Xu hướng {len(trend)} tháng"

    return f"""<!doctype html>
<html lang="vi" data-team="{_esc(team)}" data-from-month="{_esc(from_month)}" data-to-month="{_esc(to_month)}" data-period-vi="{_esc(vi_period)}" data-period-en="{_esc(en_period)}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>Biên bản retro: {_esc(team)}, {_esc(vi_period)}</title>
<script>
try {{
  var savedTheme = localStorage.getItem("report-theme");
  if (savedTheme === "dark" || savedTheme === "light") {{
    document.documentElement.dataset.theme = savedTheme;
  }}
}} catch (e) {{}}
</script>
<style>
/* Báo cáo retro — phiếu QC / sổ tay kỹ sư.
 * Palette OKLCH: giấy xanh xám, mực xanh đen, đỏ bút chì (alert), xanh dương (link/chart).
 * Tự chứa hoàn toàn: không CDN, font hệ thống, SVG inline. */
:root {{
  color-scheme: light;
  --paper: oklch(93.3% 0.010 125.7);
  --sheet: oklch(97.4% 0.007 115.7);
  --ink: oklch(24.8% 0.021 234.4);
  --ink-soft: oklch(50.0% 0.023 229.5);
  --rule: oklch(61.5% 0.012 162.0);
  --red: oklch(53.0% 0.168 29.8);
  --blue: oklch(46.0% 0.092 242.6);
  --serif: "Iowan Old Style", "Palatino Linotype", "Book Antiqua", Georgia,
           "Yu Mincho", "Hiragino Mincho ProN", "Noto Serif JP", serif;
  --sans: "Segoe UI", "Yu Gothic UI", "Hiragino Sans", "Noto Sans JP",
          system-ui, sans-serif;
}}
:root[data-theme="dark"] {{
  color-scheme: dark;
  --paper: oklch(18.6% 0.013 233.5);
  --sheet: oklch(23.6% 0.021 236.7);
  --ink: oklch(94.0% 0.009 161.3);
  --ink-soft: oklch(70.4% 0.020 218.5);
  --rule: oklch(52.8% 0.025 230.0);
  --red: oklch(66.3% 0.155 28.6);
  --blue: oklch(70.8% 0.095 239.4);
}}
@media (prefers-color-scheme: dark) {{
  :root:not([data-theme="light"]) {{
    color-scheme: dark;
    --paper: oklch(18.6% 0.013 233.5);
    --sheet: oklch(23.6% 0.021 236.7);
    --ink: oklch(94.0% 0.009 161.3);
    --ink-soft: oklch(70.4% 0.020 218.5);
    --rule: oklch(52.8% 0.025 230.0);
    --red: oklch(66.3% 0.155 28.6);
    --blue: oklch(70.8% 0.095 239.4);
  }}
}}
* {{ box-sizing: border-box; }}
html {{ background: var(--paper); overflow-x: clip; }}
body {{
  margin: 0;
  overflow-x: clip;
  color: var(--ink);
  font-family: var(--sans);
  font-size: 15px;
  line-height: 1.55;
}}
.sr-only {{
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
  white-space: nowrap;
  border: 0;
}}
a {{ color: var(--blue); }}
a:focus-visible, input:focus-visible, th:focus-visible, button:focus-visible {{
  outline: 2px solid var(--blue);
  outline-offset: 2px;
}}
.sheet {{
  position: relative;
  max-width: 1120px;
  margin: 28px auto;
  padding: 40px 48px 56px 76px;
  background: var(--sheet);
  border: 1px solid var(--rule);
}}
.sheet::before {{
  content: "";
  position: absolute;
  left: 42px;
  top: 0;
  bottom: 0;
  width: 1.5px;
  background: var(--red);
  opacity: .55;
}}
.masthead-meta {{
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 0;
  font-size: 12px;
  color: var(--ink-soft);
  margin-bottom: 18px;
}}
.masthead-meta > span:not(.lang-switch) {{
  padding-right: 28px;
  margin-right: 0;
}}
.masthead-meta > span + span:not(.lang-switch) {{
  border-left: 1px solid var(--rule);
  padding-left: 28px;
}}
.meta-tools {{
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin-left: auto;
}}
.lang-switch, .theme-switch {{
  display: inline-flex;
}}
.lang-btn, .theme-btn {{
  font-family: var(--serif);
  font-size: 12px;
  padding: 2px 10px 3px;
  background: transparent;
  color: var(--ink-soft);
  border: 1px solid var(--rule);
  cursor: pointer;
}}
.lang-btn:hover, .theme-btn:hover {{
  color: var(--ink);
  background: var(--paper);
}}
.lang-btn:active, .theme-btn:active {{ background: var(--rule); color: var(--ink); }}
.lang-btn:disabled, .theme-btn:disabled {{ opacity: .55; cursor: not-allowed; }}
.lang-btn + .lang-btn, .theme-btn + .theme-btn {{ border-left: 0; }}
.lang-btn[aria-pressed="true"], .theme-btn[aria-pressed="true"] {{
  color: var(--ink);
  font-weight: 600;
  border-color: var(--ink-soft);
  text-decoration: underline;
  text-decoration-color: var(--red);
  text-underline-offset: 3px;
}}
.masthead {{
  border-bottom: 2px solid var(--ink);
  padding-bottom: 26px;
}}
h1 {{
  font-family: var(--serif);
  font-weight: 600;
  font-size: clamp(2.4rem, 6vw, 4rem);
  line-height: 1.02;
  letter-spacing: -0.015em;
  margin: 0 0 10px;
  overflow-wrap: anywhere;
  min-width: 0;
}}
.standfirst {{
  max-width: 58ch;
  margin: 0;
  color: var(--ink-soft);
  font-size: 14px;
}}
.hero {{
  display: grid;
  grid-template-columns: minmax(0, 1.1fr) minmax(0, 1fr);
  gap: 32px;
  align-items: end;
  margin-top: 26px;
}}
.hero-cap {{
  margin: 0;
  font-family: var(--serif);
  font-style: italic;
  font-size: 16px;
  color: var(--ink-soft);
}}
.hero-number {{
  margin: 4px 0 6px;
  font-family: var(--serif);
  font-weight: 600;
  font-size: clamp(3.4rem, 8vw, 5.4rem);
  line-height: .95;
  letter-spacing: -0.02em;
  font-variant-numeric: lining-nums tabular-nums;
  overflow-wrap: anywhere;
  min-width: 0;
}}
.hero-detail {{
  margin: 0;
  font-size: 13px;
  color: var(--ink-soft);
}}
.hero-signals {{
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px 24px;
  margin: 0;
  padding: 0 0 4px;
  border-top: 1px solid var(--rule);
}}
.hero-signals div {{
  padding-top: 10px;
  border-top: 2px solid var(--ink);
}}
.hero-signals dt {{
  font-size: 12px;
  color: var(--ink-soft);
}}
.hero-signals dd {{
  margin: 2px 0 0;
  font-family: var(--serif);
  font-size: 24px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}}
.layout {{
  display: grid;
  grid-template-columns: 168px minmax(0, 1fr);
  gap: 44px;
  margin-top: 30px;
}}
.rail-sticky {{
  position: sticky;
  top: 24px;
}}
.rail-title {{
  margin: 0 0 8px;
  font-family: var(--serif);
  font-size: 14px;
  font-style: italic;
  color: var(--ink-soft);
}}
.rail nav {{
  display: flex;
  flex-direction: column;
  gap: 2px;
  border-left: 1px solid var(--rule);
}}
.rail nav a {{
  display: block;
  padding: 4px 0 4px 12px;
  font-size: 13px;
  color: var(--ink);
  text-decoration: none;
  border-left: 2px solid transparent;
  margin-left: -1px;
}}
.rail nav a:hover {{
  border-left-color: var(--blue);
  color: var(--blue);
}}
.rail nav a:active {{
  border-left-color: var(--ink);
  color: var(--ink);
}}
main section {{
  border-top: 2px solid var(--ink);
  padding: 22px 0 30px;
}}
main section:first-child {{
  border-top: 0;
  padding-top: 0;
}}
h2 {{
  font-family: var(--serif);
  font-weight: 600;
  font-size: 1.5rem;
  line-height: 1.15;
  letter-spacing: -0.01em;
  margin: 0 0 14px;
  overflow-wrap: anywhere;
  min-width: 0;
}}
h3 {{
  font-family: var(--serif);
  font-weight: 600;
  font-size: 1.02rem;
  margin: 24px 0 8px;
  overflow-wrap: anywhere;
  min-width: 0;
}}
.meta, .note {{
  color: var(--ink-soft);
  font-size: 12.5px;
}}
.note {{
  font-family: var(--serif);
  font-style: italic;
}}
table {{
  border-collapse: collapse;
  width: 100%;
  margin: 6px 0 4px;
  font-size: 13.5px;
}}
th, td {{
  text-align: left;
  padding: 7px 12px 7px 0;
  border-bottom: 1px solid var(--rule);
  vertical-align: top;
  word-break: break-word;
}}
th {{
  font-weight: 600;
  font-size: 12px;
  color: var(--ink-soft);
  border-bottom: 1.5px solid var(--ink);
}}
table.filter-table th {{
  cursor: pointer;
  user-select: none;
  white-space: nowrap;
}}
table.filter-table th:hover {{
  color: var(--ink);
  border-bottom-color: var(--blue);
}}
table.filter-table th::after {{
  content: "↕";
  display: inline-block;
  margin-left: 5px;
  font-size: 10px;
  color: var(--ink-soft);
  opacity: .55;
}}
table.filter-table th[aria-sort="ascending"]::after {{
  content: "↑";
  color: var(--blue);
  opacity: 1;
}}
table.filter-table th[aria-sort="descending"]::after {{
  content: "↓";
  color: var(--blue);
  opacity: 1;
}}
td:last-child, th:last-child {{
  padding-right: 0;
}}
td.empty {{
  color: var(--ink-soft);
  font-style: italic;
}}
.table-filter {{
  width: min(260px, 100%);
  padding: 6px 2px;
  margin: 0;
  border: 0;
  border-bottom: 1.5px solid var(--ink-soft);
  border-radius: 0;
  background: transparent;
  color: var(--ink);
  font: inherit;
  font-size: 13px;
}}
.table-filter:hover {{ border-bottom-color: var(--ink); }}
.table-filter:disabled {{ opacity: .55; cursor: not-allowed; }}
.table-filter::placeholder {{
  color: var(--ink-soft);
  font-style: italic;
}}
.filter-bar {{
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 2px 0 6px;
}}
.filter-bar .table-filter {{ margin: 0; }}
.filter-clear {{
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  padding: 0;
  border: 1px solid var(--rule);
  background: transparent;
  color: var(--ink-soft);
  font: inherit;
  font-size: 16px;
  line-height: 1;
  cursor: pointer;
}}
.filter-clear:hover {{ color: var(--ink); border-color: var(--ink-soft); }}
.filter-clear:active {{ background: var(--paper); }}
.filter-clear:disabled {{ opacity: .55; cursor: not-allowed; }}
.filter-clear[hidden] {{ display: none; }}
.table-scroll {{
  max-width: 100%;
  overflow-x: visible;
}}
.table-scroll:focus-visible, .chart-scroll:focus-visible {{
  outline: 2px solid var(--blue);
  outline-offset: 2px;
}}
.filter-empty td {{ font-style: italic; color: var(--ink-soft); }}
.chart-hint {{
  display: none;
  margin: 6px 0 0;
  font-family: var(--serif);
  font-style: italic;
  font-size: 12px;
  color: var(--ink-soft);
}}
.chart-scroll {{
  max-width: 100%;
  overflow-x: auto;
  margin: 10px 0 8px;
  scrollbar-width: thin;
}}
.chart {{
  max-width: 100%;
  height: auto;
  display: block;
  width: 100%;
  min-width: 600px;
  margin: 0;
}}
table.ledger {{
  width: 100%;
  max-width: 520px;
}}
table.ledger td:last-child, table.ledger th:last-child {{
  width: 1%;
  white-space: nowrap;
  padding-left: 48px;
  font-variant-numeric: tabular-nums;
}}
table.filter-table thead th {{
  position: sticky;
  top: 0;
  background: var(--sheet);
  z-index: 1;
}}
.chart .bar {{ fill: var(--blue); }}
.chart .bar-alert {{ fill: var(--red); }}
.chart .bar-lane {{ stroke: var(--rule); stroke-width: 1; }}
.chart .line {{ fill: none; stroke: var(--blue); stroke-width: 2.2; }}
.chart .dot {{ fill: var(--sheet); stroke: var(--blue); stroke-width: 2.5; }}
.chart .axis {{ stroke: var(--ink-soft); stroke-width: 1.5; }}
.chart .grid-line {{ stroke: var(--rule); stroke-width: 1; }}
.chart .svg-label {{ fill: var(--ink-soft); font-size: 12px; font-family: var(--sans); }}
.chart .svg-value {{ fill: var(--ink); font-size: 12px; font-family: var(--sans); }}
.chart-fig {{ margin: 12px 0 6px; }}
.chart-fig figcaption {{
  font-family: var(--serif);
  font-style: italic;
  font-size: 14px;
  color: var(--ink-soft);
}}
.quotes {{
  list-style: none;
  margin: 8px 0 0;
  padding: 0;
}}
.quote {{
  display: grid;
  grid-template-columns: 96px minmax(0, 1fr);
  gap: 14px;
  padding: 10px 0;
  border-bottom: 1px solid var(--rule);
}}
.quote-label {{
  font-family: var(--serif);
  font-style: italic;
  font-size: 13px;
  font-weight: 600;
  color: var(--blue);
}}
.quote-blocker .quote-label, .quote-major .quote-label {{ color: var(--red); }}
.quote-unclassified .quote-label {{ color: var(--ink-soft); }}
.quote-body {{
  margin: 0;
  font-family: var(--serif);
  font-size: 15.5px;
  line-height: 1.5;
  max-width: 68ch;
  white-space: pre-wrap;
}}
.repeat {{
  display: grid;
  grid-template-columns: 64px minmax(0, 1fr);
  gap: 14px;
  padding: 12px 0;
  border-bottom: 1px solid var(--rule);
  align-items: start;
}}
.repeat-count {{
  font-family: var(--serif);
  font-size: 26px;
  font-weight: 600;
  line-height: 1;
  color: var(--blue);
  font-variant-numeric: tabular-nums;
}}
.repeat-blocker .repeat-count, .repeat-major .repeat-count {{ color: var(--red); }}
.repeat-body {{
  margin: 0;
  font-family: var(--serif);
  font-size: 15.5px;
  line-height: 1.5;
  max-width: 68ch;
  white-space: pre-wrap;
}}
.repeat-src {{
  margin: 4px 0 0;
  display: flex;
  flex-wrap: wrap;
  gap: 4px 12px;
  font-size: 12px;
  color: var(--ink-soft);
}}
.repeat-label {{
  font-family: var(--serif);
  font-style: italic;
  font-weight: 600;
  color: var(--blue);
}}
.repeat-blocker .repeat-label, .repeat-major .repeat-label {{ color: var(--red); }}
.split {{
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 24px;
}}
.retro-note {{
  border-left: 3px solid var(--red);
  padding: 2px 0 2px 18px;
}}
.retro-note ul {{
  margin: 0 0 10px;
  padding-left: 18px;
  font-family: var(--serif);
  font-size: 17px;
  line-height: 1.5;
}}
.retro-note li + li {{ margin-top: 4px; }}
.retro-note p {{ margin: 0; }}
.retro-note .note {{ margin-top: 8px; }}
figcaption + .chart {{ margin-top: 4px; }}
@media (max-width: 860px) {{
  .sheet {{
    margin: 0;
    padding: 24px 20px 36px;
    border-left: 0;
    border-right: 0;
  }}
  .sheet::before {{ display: none; }}
  .masthead-meta > span:not(.lang-switch) {{
    padding-right: 14px;
  }}
  .masthead-meta > span + span:not(.lang-switch) {{
    padding-left: 14px;
  }}
  .hero {{ grid-template-columns: minmax(0, 1fr); gap: 20px; }}
  .layout {{ grid-template-columns: minmax(0, 1fr); gap: 18px; }}
  .rail-sticky {{ position: static; }}
  .rail nav {{ flex-direction: row; flex-wrap: wrap; gap: 0 14px; border-left: 0; }}
  .rail nav a {{ border-left: 0; padding: 2px 0; }}
  .split {{ grid-template-columns: minmax(0, 1fr); gap: 8px; }}
  .quote {{ grid-template-columns: 1fr; gap: 4px; }}
  .repeat {{ grid-template-columns: 44px minmax(0, 1fr); gap: 10px; }}
  .lang-btn, .theme-btn {{
    display: inline-flex;
    align-items: center;
    min-height: 44px;
    padding: 0 14px;
    font-size: 13px;
  }}
  .rail nav a {{ padding: 12px 0; }}
  .table-filter {{ min-height: 44px; padding: 11px 2px; font-size: 14px; }}
  .filter-clear {{ min-width: 44px; min-height: 44px; }}
  .table-scroll {{ overflow-x: auto; }}
  .table-scroll .filter-table {{ min-width: 660px; }}
  .filter-table th {{ padding-top: 12px; padding-bottom: 12px; }}
}}
@media (max-width: 600px) {{
  .chart-hint {{ display: block; }}
}}
@media (prefers-reduced-motion: reduce) {{
  * {{ scroll-behavior: auto; }}
}}
</style>
</head>
<body>
<div class="sheet">
  <header class="masthead">
    <div class="masthead-meta">
      <span>{_t("meta.report", "Báo cáo chất lượng team")}</span>
      <span>{_t("meta.month", vi_period, month=from_month) if single else _t("meta.period", vi_period, **{"from": from_month, "to": to_month})}</span>
      <span>{_t("meta.created", vi_created, date=generated)}</span>
      <div class="meta-tools">
        <span class="lang-switch" role="group" aria-label="Ngôn ngữ / Language">
          <button type="button" class="lang-btn" data-lang="vi" aria-pressed="true">Tiếng Việt</button>
          <button type="button" class="lang-btn" data-lang="en" aria-pressed="false">English</button>
        </span>
        <span class="theme-switch" role="group" aria-label="Chủ đề" data-i18n-aria="theme.group">
          <button type="button" class="theme-btn" data-theme-choice="light" aria-pressed="true" data-i18n="theme.light">Sáng</button>
          <button type="button" class="theme-btn" data-theme-choice="dark" aria-pressed="false" data-i18n="theme.dark">Tối</button>
        </span>
      </div>
    </div>
    <h1>{_esc(team)}</h1>
    <p class="standfirst">{_t("standfirst", "Báo cáo gộp theo team, không đánh giá cá nhân. Comment được phân loại bằng keyword và độ khó ticket là heuristic — nên đối chiếu lại khi họp retro.")}</p>
    <div class="hero">
      <div>
        <p class="hero-cap">{_t("hero.cap", "Tỷ lệ hoàn thành ticket trong kỳ")}</p>
        <p class="hero-number">{_esc(_pct(completion))}</p>
        <p class="hero-detail">{_t("hero.detail", vi_hero, closed=_fmt(closed_in), total=_fmt(in_list))}</p>
      </div>
      <dl class="hero-signals">
        <div><dt>{_t("sig.closed", "Ticket đóng mỗi thành viên")}</dt><dd>{_esc(_fmt(tic.get("closed_per_member")))}</dd></div>
        <div><dt>{_t("sig.merged", "PR merge mỗi thành viên")}</dt><dd>{_esc(_fmt(pr.get("merged_per_member")))}</dd></div>
        <div><dt>{_t("sig.blocker", "Tỷ lệ comment blocker/major")}</dt><dd>{_esc(_pct(com.get("blocker_major_ratio")))}</dd></div>
        <div><dt>{_t("sig.linked", "PR có gắn ticket")}</dt><dd>{_esc(_pct(pr.get("prs_with_ticket_ratio")))}</dd></div>
      </dl>
    </div>
  </header>

  <div class="layout">
    <aside class="rail">
      <div class="rail-sticky">
        <p class="rail-title">{_t("rail.title", "Trong báo cáo")}</p>
        <nav aria-label="Mục lục" data-i18n-aria="nav.toc">
          <a href="#overview">{_t("nav.overview", "Tổng quan")}</a>
          <a href="#pr">{_t("nav.pr", "Dòng chảy PR")}</a>
          <a href="#comments">{_t("nav.comments", "Chất lượng comment")}</a>
          <a href="#repeated">{_t("nav.repeated", "Lặp lại")}</a>
          <a href="#tickets">{_t("nav.tickets", "Ticket")}</a>
          <a href="#trend">{_t("nav.trend", "Xu hướng")}</a>
          <a href="#retro">{_t("nav.retro", "Điểm cần bàn")}</a>
          <a href="#detail">{_t("nav.detail", "Chi tiết")}</a>
        </nav>
      </div>
    </aside>

    <main>
      <section id="overview">
        <h2>{_t("sec.overview", "Tổng quan")}</h2>
        {_ledger([
            [("ov.in_list", "Ticket trong danh sách kỳ"), tic.get("in_list")],
            [("ov.closed", "Ticket đóng trong kỳ"), tic.get("closed_in_month")],
            [("ov.pr_opened", "PR mở trong kỳ"), pr.get("opened")],
            [("ov.pr_merged", "PR merge trong kỳ"), pr.get("merged")],
        ])}
      </section>

      <section id="pr">
        <h2>{_t("sec.pr", "Dòng chảy PR")}</h2>
        {_ledger([
            [("pr.merge", "Thời gian merge PR, trung vị (giờ)"), pr.get("median_merge_hours")],
            [("pr.first_review", "Review đầu tiên, trung vị (giờ)"), pr.get("median_first_review_hours")],
            [("pr.comments", "Comment mỗi PR, trung vị"), pr.get("median_comments_per_pr")],
            [("pr.size", "Kích thước PR, trung vị (dòng)"), pr.get("median_pr_size")],
        ])}
      </section>

      <section id="comments">
        <h2>{_t("sec.comments", "Chất lượng comment")}</h2>
        <p class="meta">{_t("comments.meta", vi_comments, bm=_pct(com.get("blocker_major_ratio")), un=_pct(com.get("unclassified_ratio")), total=_fmt(com.get("total", 0)))}</p>
        {comment_chart}
        <h3>{_t("examples.title", "Ví dụ comment, ẩn tác giả")}</h3>
        {examples_html}
      </section>

      <section id="repeated">
        <h2>{_t("sec.repeated", "Comment lặp lại")}</h2>
        {repeated_html}
      </section>

      <section id="tickets">
        <h2>{_t("sec.tickets", "Ticket")}</h2>
        {_ledger([
            [("ov.in_list", "Ticket trong danh sách kỳ"), tic.get("in_list")],
            [("ov.closed", "Ticket đóng trong kỳ"), tic.get("closed_in_month")],
            [("tickets.completion", "Tỷ lệ hoàn thành"), _pct(tic.get("completion_rate"))],
            [("tickets.closed_per_member", "Ticket đóng mỗi thành viên"), tic.get("closed_per_member")],
            [("tickets.lead", "Lead time, trung vị (ngày)"), tic.get("median_lead_days")],
            [("tickets.open_long", f"Ticket mở quá {OPEN_LONG_DAYS} ngày",
              {"days": OPEN_LONG_DAYS}), tic.get("open_too_long")],
            [("tickets.blocker", "Ticket có comment blocker/major"), _pct(tic.get("tickets_with_blocker_ratio"))],
            [("tickets.linked_prs", "PR liên kết mỗi ticket, trung vị"), tic.get("median_prs_per_ticket")],
            [("tickets.to_merge", "Ticket đến PR merge, trung vị (ngày)"), tic.get("median_ticket_to_merge_days")],
        ])}
        <h3>{_t("tickets.difficulty_title", "Phân bố độ khó")}</h3>
        {difficulty_chart}
        <p class="meta">{_t("tickets.thresholds", vi_thresholds, low=_fmt(DIFFICULTY_LOW), high=_fmt(DIFFICULTY_HIGH))}</p>
        <h3>{_t("tickets.breakdown_title", "Thành phần điểm độ khó, trung bình")}</h3>
        {_table([("col.component", "Thành phần độ khó"), ("col.avg", "Điểm trung bình")], [[COMPONENT_LABELS.get(k, k), v] for k, v in breakdown.items()])}
        <div class="split">
          <div>
            <h3>{_t("tickets.type_title", "Theo loại ticket")}</h3>
            {_table([("col.type", "Loại"), ("col.ticket_count", "Số ticket")], [[k, v] for k, v in (tic.get("type_counts") or {}).items()])}
          </div>
          <div>
            <h3>{_t("tickets.status_title", "Theo status")}</h3>
            {_table([("col.status", "Status"), ("col.ticket_count", "Số ticket")], [[k, v] for k, v in (tic.get("status_counts") or {}).items()])}
          </div>
        </div>
      </section>

      <section id="trend">
        <h2>{_t("sec.trend", vi_trend_title, n=len(trend))}</h2>
        <figure class="chart-fig">
          <figcaption>{_t("trend.fig_bm", "Tỷ lệ comment blocker/major theo tháng")}</figcaption>
          {_svg_line(trend_months, trend_bm, percent=True,
                     aria=("chart.trend.bm.aria", "Tỷ lệ comment blocker/major theo tháng: {data}"))}
        </figure>
        <figure class="chart-fig">
          <figcaption>{_t("trend.fig_merge", "Thời gian merge PR, trung vị (giờ)")}</figcaption>
          {_svg_line(trend_months, trend_merge,
                     aria=("chart.trend.merge.aria", "Thời gian merge PR trung vị theo tháng (giờ): {data}"))}
        </figure>
        {_table(
            [("col.month", "Tháng"), ("col.completion", "Tỷ lệ hoàn thành"),
             ("col.bm", "Blocker/major"), ("col.unclassified", "Chưa phân loại"),
             ("col.merge_hours", "Merge, trung vị (giờ)")],
            [[
                t.get("month"),
                _pct((t.get("tickets") or {}).get("completion_rate")),
                _pct((t.get("comments") or {}).get("blocker_major_ratio")),
                _pct((t.get("comments") or {}).get("unclassified_ratio")),
                (t.get("pr") or {}).get("median_merge_hours"),
            ] for t in trend],
        )}
      </section>

      <section id="retro">
        <h2>{_t("sec.retro", "Điểm cần bàn trong retro")}</h2>
        {retro_html}
      </section>

      <section id="detail">
        <h2>{_t("sec.detail", "Chi tiết")}</h2>
        <h3>{_t("sec.tickets", "Ticket")}</h3>
        {_filtered_table(
            [("col.key", "Key"), ("col.type", "Loại"), ("col.status", "Status"),
             ("col.points", "Points"), ("col.difficulty", "Độ khó"),
             ("col.score", "Điểm"), ("col.closed_at", "Đóng lúc")],
            ticket_rows,
            ("detail.tickets_caption", "Chi tiết ticket"),
        )}
        <h3>PR</h3>
        {_filtered_table(
            [("col.repo", "Repo"), ("col.number", "Số"), ("col.title", "Tiêu đề"),
             ("col.state", "State"), ("col.created_at", "Tạo lúc"),
             ("col.merged_at", "Merge lúc"), ("col.tickets", "Ticket")],
            pr_rows,
            ("detail.pr_caption", "Chi tiết PR"),
        )}
      </section>
    </main>
  </div>
</div>
<script>
document.querySelectorAll("table.filter-table").forEach(function (table) {{
  var wrap = table.closest(".table-scroll");
  var bar = wrap ? wrap.previousElementSibling : null;
  var input = bar ? bar.querySelector(".table-filter") : null;
  var clear = bar ? bar.querySelector(".filter-clear") : null;
  var tbody = table.querySelector("tbody");
  var emptyRow = tbody.querySelector(".filter-empty");
  function applyFilter() {{
    if (!input) return;
    var q = input.value.trim().toLowerCase();
    var shown = 0;
    tbody.querySelectorAll("tr:not(.filter-empty)").forEach(function (tr) {{
      var hit = q === "" || tr.textContent.toLowerCase().indexOf(q) !== -1;
      tr.style.display = hit ? "" : "none";
      if (hit) shown++;
    }});
    if (emptyRow) emptyRow.hidden = !(q !== "" && shown === 0);
    if (clear) clear.hidden = q === "";
  }}
  if (input) input.addEventListener("input", applyFilter);
  if (clear) clear.addEventListener("click", function () {{
    if (!input) return;
    input.value = "";
    applyFilter();
    input.focus();
  }});
  table.querySelectorAll("th").forEach(function (th, idx) {{
    th.tabIndex = 0;
    function toggle() {{
      var rows = Array.prototype.slice.call(
        tbody.querySelectorAll("tr:not(.filter-empty)")
      );
      var asc = th.dataset.dir !== "asc";
      rows.sort(function (a, b) {{
        var x = (a.children[idx] || {{}}).textContent || "";
        var y = (b.children[idx] || {{}}).textContent || "";
        var sx = x.trim(), sy = y.trim();
        var nx = sx !== "" && !isNaN(Number(sx)) ? Number(sx) : null;
        var ny = sy !== "" && !isNaN(Number(sy)) ? Number(sy) : null;
        if (nx !== null && ny !== null) return asc ? nx - ny : ny - nx;
        return asc ? x.localeCompare(y) : y.localeCompare(x);
      }});
      rows.forEach(function (tr) {{ tbody.appendChild(tr); }});
      if (emptyRow) tbody.appendChild(emptyRow);
      th.dataset.dir = asc ? "asc" : "desc";
      table.querySelectorAll("th").forEach(function (other) {{
        if (other === th) other.setAttribute("aria-sort", asc ? "ascending" : "descending");
        else other.removeAttribute("aria-sort");
      }});
    }}
    th.addEventListener("click", toggle);
    th.addEventListener("keydown", function (ev) {{
      if (ev.key === "Enter" || ev.key === " ") {{ ev.preventDefault(); toggle(); }}
    }});
  }});
}});
</script>
<script>
(function () {{
  var EN = {en_json};
  var RETRO_EN = {retro_json};
  var RETRO_DAYS_VI = "Ticket mở quá " + {OPEN_LONG_DAYS} + " ngày";
  var RETRO_DAYS_EN = "Tickets open over " + {OPEN_LONG_DAYS} + " days";
  function fill(tpl, el) {{
    if (!el.dataset.vals) return tpl;
    try {{
      var vals = JSON.parse(el.dataset.vals);
      return tpl.replace(/\\{{(\\w+)\\}}/g, function (m, k) {{
        return vals[k] !== undefined ? vals[k] : m;
      }});
    }} catch (e) {{ return tpl; }}
  }}
  function applyLang(lang) {{
    var en = lang === "en";
    document.documentElement.lang = en ? "en" : "vi";
    var root = document.documentElement;
    var titleTpl = en ? "Retro report: {{team}}, {{period}}"
                      : "Biên bản retro: {{team}}, {{period}}";
    document.title = titleTpl
      .replace("{{team}}", root.dataset.team || "")
      .replace("{{period}}", en ? (root.dataset.periodEn || "") : (root.dataset.periodVi || ""));
    document.querySelectorAll("[data-i18n]").forEach(function (el) {{
      if (el.dataset.vi === undefined) el.dataset.vi = el.textContent;
      var key = el.dataset.i18n;
      var tpl = en ? (EN[key] || el.dataset.vi) : el.dataset.vi;
      el.textContent = fill(tpl, el);
    }});
    document.querySelectorAll("[data-i18n-aria]").forEach(function (el) {{
      if (el.dataset.viAria === undefined) el.dataset.viAria = el.getAttribute("aria-label") || "";
      var key = el.dataset.i18nAria;
      var tpl = en ? (EN[key] || el.dataset.viAria) : el.dataset.viAria;
      el.setAttribute("aria-label", fill(tpl, el));
    }});
    document.querySelectorAll("[data-i18n-placeholder]").forEach(function (el) {{
      if (el.dataset.viPlaceholder === undefined) el.dataset.viPlaceholder = el.getAttribute("placeholder") || "";
      var key = el.dataset.i18nPlaceholder;
      el.setAttribute("placeholder", en ? (EN[key] || el.dataset.viPlaceholder) : el.dataset.viPlaceholder);
    }});
    document.querySelectorAll("[data-i18n-list='retro'] li").forEach(function (li) {{
      if (li.dataset.vi === undefined) li.dataset.vi = li.textContent;
      var vi = li.dataset.vi;
      if (en) {{
        var mapped = RETRO_EN[vi];
        if (mapped === undefined && vi === RETRO_DAYS_VI) mapped = RETRO_DAYS_EN;
        li.textContent = mapped !== undefined ? mapped : vi;
      }} else {{
        li.textContent = vi;
      }}
    }});
    document.querySelectorAll(".lang-btn").forEach(function (btn) {{
      btn.setAttribute("aria-pressed", btn.dataset.lang === lang ? "true" : "false");
    }});
  }}
  document.querySelectorAll(".lang-btn").forEach(function (btn) {{
    btn.addEventListener("click", function () {{
      applyLang(btn.dataset.lang);
      try {{ localStorage.setItem("report-lang", btn.dataset.lang); }} catch (e) {{}}
    }});
  }});
  try {{
    if (localStorage.getItem("report-lang") === "en") applyLang("en");
  }} catch (e) {{}}
}})();
</script>
<script>
(function () {{
  var root = document.documentElement;
  var darkQuery = null;
  try {{ darkQuery = window.matchMedia("(prefers-color-scheme: dark)"); }} catch (e) {{}}
  function current() {{
    var t = root.dataset.theme;
    if (t === "dark" || t === "light") return t;
    return darkQuery && darkQuery.matches ? "dark" : "light";
  }}
  function sync() {{
    var active = current();
    document.querySelectorAll(".theme-btn").forEach(function (btn) {{
      btn.setAttribute("aria-pressed", btn.dataset.themeChoice === active ? "true" : "false");
    }});
  }}
  document.querySelectorAll(".theme-btn").forEach(function (btn) {{
    btn.addEventListener("click", function () {{
      root.dataset.theme = btn.dataset.themeChoice;
      try {{ localStorage.setItem("report-theme", btn.dataset.themeChoice); }} catch (e) {{}}
      sync();
    }});
  }});
  if (darkQuery) {{
    try {{ darkQuery.addEventListener("change", sync); }} catch (e) {{}}
  }}
  sync();
}})();
</script>
</body>
</html>
"""


def write_html_report(report: dict, out_dir="reports", filename: str | None = None) -> Path:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    suffix = report["from_month"] if report["from_month"] == report["to_month"] else f"{report['from_month']}_{report['to_month']}"
    name = filename or f"{report['team']}-{suffix}.html"
    path = out / name
    path.write_text(_render_html(report), encoding="utf-8")
    return path
