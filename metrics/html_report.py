import datetime as dt
import html
import math
from pathlib import Path

import pandas as pd

from metrics.classify import LABELS
from metrics.difficulty import DIFFICULTY_HIGH, DIFFICULTY_LOW
from metrics.report import OPEN_LONG_DAYS

DASH = "—"


def _esc(v) -> str:
    return html.escape("" if v is None else str(v), quote=True)


def _is_missing(v) -> bool:
    if v is None:
        return True
    try:
        return bool(pd.isna(v))
    except (TypeError, ValueError):
        return False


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


def _table(headers: list[str], rows: list[list], css_class: str = "") -> str:
    head = "".join(f"<th>{_esc(h)}</th>" for h in headers)
    if not rows:
        body = f'<tr><td colspan="{len(headers)}" class="empty">Chưa có dữ liệu</td></tr>'
    else:
        body = "".join(
            "<tr>" + "".join(f"<td>{_cell(c)}</td>" for c in row) + "</tr>"
            for row in rows
        )
    cls = f' class="{css_class}"' if css_class else ""
    return f"<table{cls}><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def _filtered_table(headers: list[str], rows: list[list]) -> str:
    return (
        '<input class="table-filter" type="search" placeholder="Lọc bảng...">'
        + _table(headers, rows, "filter-table")
    )


def _svg_bar(items: dict[str, float], label_w: int = 130, bar_h: int = 22,
             gap: int = 8, width: int = 560) -> str:
    row_h = bar_h + gap
    height = len(items) * row_h + gap
    max_val = max([float(v or 0) for v in items.values()] + [0])
    bar_area = width - label_w - 70
    parts = []
    for i, (label, value) in enumerate(items.items()):
        y = gap + i * row_h
        val = float(value or 0)
        w = 0 if max_val <= 0 else max(bar_area * val / max_val, 2) if val > 0 else 0
        tip = f"{label}: {_fmt(value)}"
        parts.append(
            f'<text x="{label_w - 8}" y="{y + bar_h * 0.72}" text-anchor="end" '
            f'class="axis-label">{_esc(label)}</text>'
            f'<rect x="{label_w}" y="{y}" width="{w:.1f}" height="{bar_h}" rx="4" '
            f'class="bar"><title>{_esc(tip)}</title></rect>'
            f'<text x="{label_w + w + 6:.1f}" y="{y + bar_h * 0.72}" '
            f'class="value-label">{_esc(_fmt(value))}</text>'
        )
    return (
        f'<svg viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
        f'role="img" class="chart">{"".join(parts)}</svg>'
    )


def _svg_line(months: list[str], values: list, width: int = 560, height: int = 210) -> str:
    left, right, top, bottom = 46, 16, 14, 30
    plot_w = width - left - right
    plot_h = height - top - bottom
    nums = [float(v) if v is not None and not _is_missing(v) else None for v in values]
    known = [v for v in nums if v is not None]
    max_val = max(known) if known and max(known) > 0 else 1.0
    n = max(len(months), 1)

    def x_at(i: int) -> float:
        return left + (plot_w * i / (n - 1) if n > 1 else plot_w / 2)

    def y_at(v: float) -> float:
        return top + plot_h - plot_h * (v / max_val)

    parts = [
        f'<line x1="{left}" y1="{top + plot_h}" x2="{width - right}" y2="{top + plot_h}" class="axis"/>',
        f'<text x="{left - 8}" y="{top + 8}" text-anchor="end" class="axis-label">{_esc(_fmt(max_val))}</text>',
        f'<text x="{left - 8}" y="{top + plot_h}" text-anchor="end" class="axis-label">0</text>',
    ]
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
                f"<title>{_esc(months[i])}: {_esc(_fmt(v))}</title></circle>"
            )
    if n == 1:
        parts.append(
            f'<text x="{x_at(0):.1f}" y="{height - 8}" text-anchor="middle" '
            f'class="axis-label">{_esc(months[0])}</text>'
        )
    else:
        step = max(1, n // 6)
        for i, m in enumerate(months):
            if i % step == 0 or i == n - 1:
                parts.append(
                    f'<text x="{x_at(i):.1f}" y="{height - 8}" text-anchor="middle" '
                    f'class="axis-label">{_esc(m)}</text>'
                )
    return (
        f'<svg viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
        f'role="img" class="chart">{"".join(parts)}</svg>'
    )


def _frame_rows(df, columns: list[str]) -> list[list]:
    if df is None or df.empty:
        return []
    rows = []
    for _, row in df.iterrows():
        rows.append([row[c] if c in df.columns else None for c in columns])
    return rows


def _kpi(label: str, value) -> str:
    return (
        f'<div class="kpi"><div class="kpi-value">{_esc(_fmt(value))}</div>'
        f'<div class="kpi-label">{_esc(label)}</div></div>'
    )


def _month_bounds(year_month: str) -> tuple[pd.Timestamp, pd.Timestamp]:
    start = pd.Timestamp(f"{year_month}-01", tz="UTC")
    return start, start + pd.offsets.MonthBegin(1)


def _render_html(report: dict) -> str:
    team = report.get("team", "")
    month = report.get("month", "")
    cur = report.get("current") or {}
    pr = cur.get("pr") or {}
    com = cur.get("comments") or {}
    tic = cur.get("tickets") or {}
    trend = report.get("trend") or []
    retro = report.get("retro") or []
    examples = report.get("examples") or {}
    frames = report.get("frames") or {}

    kpis = "".join([
        _kpi("Tỷ lệ hoàn thành", tic.get("completion_rate")),
        _kpi("Ticket đóng trong tháng", tic.get("closed_in_month")),
        _kpi("Ticket đóng / thành viên", tic.get("closed_per_member")),
        _kpi("PR mở", pr.get("opened")),
        _kpi("PR merge", pr.get("merged")),
        _kpi("PR merge / thành viên", pr.get("merged_per_member")),
        _kpi("Tỷ lệ PR gắn ticket", pr.get("prs_with_ticket_ratio")),
        _kpi("Tỷ lệ blocker/major", com.get("blocker_major_ratio")),
    ])

    pr_table = _table(
        ["Chỉ số", "Giá trị"],
        [
            ["Median merge hours", pr.get("median_merge_hours")],
            ["Median first review hours", pr.get("median_first_review_hours")],
            ["Median comments / PR", pr.get("median_comments_per_pr")],
            ["Median PR size (dòng)", pr.get("median_pr_size")],
        ],
    )

    counts = com.get("counts") or {label: 0 for label in LABELS}
    comment_chart = _svg_bar({label: counts.get(label, 0) for label in LABELS})
    examples_rows = [
        [label, " | ".join(bodies)]
        for label, bodies in examples.items()
        if bodies
    ]

    difficulty_chart = _svg_bar({k: (tic.get("difficulty_counts") or {}).get(k, 0)
                                 for k in ("low", "medium", "high")})
    breakdown = tic.get("difficulty_breakdown") or {}
    ticket_summary = _table(
        ["Chỉ số", "Giá trị"],
        [
            ["Ticket trong danh sách tháng", tic.get("in_list")],
            ["Ticket đóng trong tháng", tic.get("closed_in_month")],
            ["Tỷ lệ hoàn thành", tic.get("completion_rate")],
            ["Ticket đóng / thành viên", tic.get("closed_per_member")],
            ["Median lead days", tic.get("median_lead_days")],
            [f"Ticket mở quá {OPEN_LONG_DAYS} ngày", tic.get("open_too_long")],
            ["Ticket có blocker/major", tic.get("tickets_with_blocker_ratio")],
            ["Median PRs / ticket", tic.get("median_prs_per_ticket")],
            ["Median ticket → PR merge days", tic.get("median_ticket_to_merge_days")],
        ],
    )
    breakdown_table = _table(
        ["Thành phần độ khó", "Điểm TB"],
        [[k, v] for k, v in breakdown.items()],
    )
    type_table = _table(["Loại", "Số ticket"], [[k, v] for k, v in (tic.get("type_counts") or {}).items()])
    status_table = _table(["Status", "Số ticket"], [[k, v] for k, v in (tic.get("status_counts") or {}).items()])

    trend_months = [t.get("month") for t in trend]
    trend_bm = [(t.get("comments") or {}).get("blocker_major_ratio") for t in trend]
    trend_merge = [(t.get("pr") or {}).get("median_merge_hours") for t in trend]
    trend_table = _table(
        ["Tháng", "Tỷ lệ hoàn thành", "Tỷ lệ blocker/major", "Tỷ lệ unclassified", "Median merge hours"],
        [[
            t.get("month"),
            (t.get("tickets") or {}).get("completion_rate"),
            (t.get("comments") or {}).get("blocker_major_ratio"),
            (t.get("comments") or {}).get("unclassified_ratio"),
            (t.get("pr") or {}).get("median_merge_hours"),
        ] for t in trend],
    )

    if retro:
        retro_html = "<ul>" + "".join(f"<li>{_esc(line)}</li>" for line in retro) + "</ul>"
    else:
        retro_html = "<p>Không có điểm nổi bật tự động trong tháng này.</p>"
    retro_html += (
        "<p class=\"note\">Lưu ý: số liệu tự động theo heuristic rule/keyword, "
        "cần team kiểm chứng lại trước khi kết luận.</p>"
    )

    ticket_frame = frames.get("tickets")
    month_keys = report.get("month_keys")
    if month_keys is not None and ticket_frame is not None and not ticket_frame.empty:
        ticket_frame = ticket_frame[ticket_frame["key"].isin(set(month_keys))]

    pr_frame = frames.get("prs")
    if pr_frame is not None and not pr_frame.empty:
        start, end = _month_bounds(month)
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

    generated = dt.date.today().isoformat()
    return f"""<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Báo cáo team {_esc(team)} — {_esc(month)}</title>
<style>
:root {{
  color-scheme: light;
  --surface-0: #f8f8f7;
  --surface-1: #ffffff;
  --border: #e2e2e0;
  --text-primary: #191919;
  --text-secondary: #666666;
  --series-1: #257de0;
}}
@media (prefers-color-scheme: dark) {{
  :root {{
    color-scheme: dark;
    --surface-0: #111111;
    --surface-1: #191919;
    --border: #333333;
    --text-primary: #efefef;
    --text-secondary: #9c9c9c;
    --series-1: #338ced;
  }}
}}
* {{ box-sizing: border-box; }}
body {{ margin: 0; background: var(--surface-0); color: var(--text-primary);
  font: 14px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif; }}
main {{ max-width: 1024px; margin: 0 auto; padding: 24px 16px 64px; }}
h1 {{ font-size: 24px; margin: 0 0 4px; }}
h2 {{ font-size: 18px; margin: 0 0 12px; }}
h3 {{ font-size: 14px; margin: 16px 0 8px; }}
section {{ background: var(--surface-1); border: 1px solid var(--border);
  border-radius: 10px; padding: 20px; margin: 16px 0; }}
.meta, .note {{ color: var(--text-secondary); font-size: 12px; }}
.kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 12px; }}
.kpi {{ border: 1px solid var(--border); border-radius: 8px; padding: 12px; }}
.kpi-value {{ font-size: 22px; font-weight: 600; }}
.kpi-label {{ color: var(--text-secondary); font-size: 12px; }}
table {{ border-collapse: collapse; width: 100%; margin: 8px 0; font-size: 13px; }}
th, td {{ text-align: left; padding: 6px 8px; border-bottom: 1px solid var(--border);
  vertical-align: top; word-break: break-word; }}
th {{ color: var(--text-secondary); font-weight: 600; cursor: pointer; user-select: none; }}
td.empty {{ color: var(--text-secondary); font-style: italic; }}
.table-filter {{ padding: 6px 8px; margin: 4px 0; border: 1px solid var(--border);
  border-radius: 6px; background: var(--surface-1); color: var(--text-primary); }}
.chart {{ max-width: 100%; height: auto; display: block; margin: 8px 0; }}
.chart .bar {{ fill: var(--series-1); }}
.chart .line {{ fill: none; stroke: var(--series-1); stroke-width: 2; }}
.chart .dot {{ fill: var(--series-1); stroke: var(--surface-1); stroke-width: 2; }}
.chart .axis {{ stroke: var(--border); stroke-width: 1; }}
.chart .axis-label, .chart .value-label {{ fill: var(--text-secondary); font-size: 11px; }}
.chart .value-label {{ fill: var(--text-primary); }}
nav a {{ color: inherit; margin-right: 10px; font-size: 12px; }}
</style>
</head>
<body>
<main>
<header>
  <h1>Báo cáo chất lượng team — {_esc(team)}</h1>
  <p class="meta">Tháng {_esc(month)} · Tạo ngày {_esc(generated)} · Báo cáo gộp theo team, không đánh giá cá nhân.</p>
  <nav>
    <a href="#overview">Tổng quan</a><a href="#pr">PR</a><a href="#comments">Comment</a>
    <a href="#tickets">Ticket</a><a href="#trend">Xu hướng</a><a href="#retro">Retro</a><a href="#detail">Chi tiết</a>
  </nav>
</header>

<section id="overview">
  <h2>Tổng quan</h2>
  <div class="kpis">{kpis}</div>
</section>

<section id="pr">
  <h2>Dòng chảy PR</h2>
  {pr_table}
</section>

<section id="comments">
  <h2>Chất lượng comment</h2>
  <p class="meta">Tỷ lệ blocker/major: {_esc(_fmt(com.get("blocker_major_ratio")))} · Tỷ lệ chưa phân loại: {_esc(_fmt(com.get("unclassified_ratio")))} · Tổng: {_esc(_fmt(com.get("total", 0)))}</p>
  {comment_chart}
  <h3>Ví dụ comment (ẩn tác giả)</h3>
  {_table(["Nhãn", "Ví dụ"], examples_rows)}
</section>

<section id="tickets">
  <h2>Ticket</h2>
  {ticket_summary}
  <h3>Phân bố độ khó</h3>
  {difficulty_chart}
  <p class="meta">Ngưỡng độ khó: low &lt; {_esc(_fmt(DIFFICULTY_LOW))}, medium &lt; {_esc(_fmt(DIFFICULTY_HIGH))}, high &ge; {_esc(_fmt(DIFFICULTY_HIGH))}.</p>
  <h3>Thành phần điểm độ khó</h3>
  {breakdown_table}
  <h3>Theo loại</h3>
  {type_table}
  <h3>Theo status</h3>
  {status_table}
</section>

<section id="trend">
  <h2>Xu hướng {len(trend)} tháng</h2>
  <h3>Tỷ lệ comment blocker/major</h3>
  {_svg_line(trend_months, trend_bm)}
  <h3>Median merge hours</h3>
  {_svg_line(trend_months, trend_merge)}
  {trend_table}
</section>

<section id="retro">
  <h2>Điểm cần bàn trong retro</h2>
  {retro_html}
</section>

<section id="detail">
  <h2>Chi tiết</h2>
  <h3>Ticket</h3>
  {_filtered_table(["Key", "Loại", "Status", "Points", "Độ khó", "Điểm", "Đóng lúc"], ticket_rows)}
  <h3>PR</h3>
  {_filtered_table(["Repo", "Số", "Tiêu đề", "State", "Tạo lúc", "Merge lúc", "Ticket"], pr_rows)}
</section>
</main>
<script>
document.querySelectorAll("table.filter-table").forEach(function (table) {{
  var input = table.previousElementSibling;
  if (input && input.classList.contains("table-filter")) {{
    input.addEventListener("input", function () {{
      var q = input.value.toLowerCase();
      table.querySelectorAll("tbody tr").forEach(function (tr) {{
        tr.style.display = tr.textContent.toLowerCase().indexOf(q) === -1 ? "none" : "";
      }});
    }});
  }}
  table.querySelectorAll("th").forEach(function (th, idx) {{
    th.addEventListener("click", function () {{
      var tbody = table.querySelector("tbody");
      var rows = Array.prototype.slice.call(tbody.querySelectorAll("tr"));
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
      th.dataset.dir = asc ? "asc" : "desc";
    }});
  }});
}});
</script>
</body>
</html>
"""


def write_html_report(report: dict, out_dir="reports", filename: str | None = None) -> Path:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    name = filename or f"{report['team']}-{report['month']}.html"
    path = out / name
    path.write_text(_render_html(report), encoding="utf-8")
    return path
