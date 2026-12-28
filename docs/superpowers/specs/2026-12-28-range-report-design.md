# Design: Report theo kỳ tháng (range) + giữ báo cáo 1 tháng

Ngày: 2026-12-28

## Ý định và lý do

Manager cần báo cáo phủ một khoảng tháng chọn được (ví dụ `2026-01` → `2026-12`) trong **một** file, thay vì mỗi tháng một file. Mặc định (không truyền tháng) là **toàn bộ dữ liệu hiện có** của team. Báo cáo 1 tháng vẫn được giữ nguyên như trước (chọn `--month`), kể cả tên file, trend 6 tháng và retro so tháng trước.

Phase/comment/difficulty/fetch/raw schema không đổi.

## Mục tiêu

- `build_team_report` nhận khoảng tháng (`from_month`, `to_month`); gọi kiểu cũ chỉ 1 tháng vẫn chạy như trước.
- CLI thêm `--from-month`/`--to-month`; giữ `--month`; không truyền tháng nào = toàn bộ data.
- HTML, Excel, processed CSV phản ánh đúng kỳ; một file cho kỳ (`<team>-<from>_<to>.html/.xlsx`), một tháng giữ `<team>-<month>.*`.
- Nhãn HTML và output đổi "tháng" → "kỳ" khi phạm vi là kỳ; test, demo, docs cập nhật.

## Không nằm trong phạm vi (non-goals)

- Không đổi fetch/raw schema, không thêm nguồn dữ liệu.
- Không đổi công thức metric, bảng keyword label/phase, độ khó.
- Không thêm/bớt sheet Excel hay section HTML (chỉ đổi phạm vi dữ liệu và nhãn).
- Không so sánh với kỳ trước cùng độ dài ở range mode (retro range chỉ dùng rule tuyệt đối).
- Không gộp nhiều team vào một report.
- Không đổi định nghĩa scope ticket tháng (CSV tháng ∪ key từ PR).

## Anti-goals

- Làm vỡ hành vi báo cáo 1 tháng hiện tại (tên file, trend 6 tháng, retro so tháng trước).
- Lệch scope giữa CSV, HTML và Excel trong cùng một lần chạy.
- Lọt dữ liệu ngoài kỳ vào các bảng của kỳ (trừ các tháng trend context cố ý của chế độ 1 tháng).
- Báo cáo nhiều tháng nhưng nhãn vẫn nói "tháng này".

## Ràng buộc

- Mọi timestamp UTC; bucket theo ngày event như hiện tại.
- `report.py` chỉ import hàm public từ module metrics.
- An toàn Excel (formula injection, ký tự điều khiển, naive UTC, không cột người) giữ nguyên.
- `--month` không dùng chung với `--from-month`/`--to-month`.

## Phương án đã cân nhắc

1. **Mở rộng `build_team_report` nhận khoảng tháng, giữ chế độ 1 tháng legacy (đã chọn)** — một pipeline, scope/metrics nhất quán cho cả CSV/HTML/Excel.
2. Gọi báo cáo từng tháng rồi merge output — khó dedupe ticket/PR/comment trùng tháng, metric kỳ không nhất quán, phải viết merge HTML/Excel.
3. Pipeline báo cáo kỳ song song với pipeline tháng — nhân đôi logic scope/classify/metrics/HTML/Excel, dễ lệch.

Chọn phương án 1.

## Quyết định thiết kế

### Hai chế độ của `build_team_report`

Chữ ký mới (giữ vị trí tham số để call site hiện tại dùng keyword không đổi):

```python
def build_team_report(
    team: str,
    from_month: str,
    to_month: str | None = None,
    data_dir="data/raw",
    teams_path="teams.yml",
    teams_dir="teams",
    prev_months: int = 5,
) -> dict
```

- **Single-month mode (legacy)**: `to_month is None`.
  - Scope kỳ = đúng `from_month`.
  - Trend = `months_window(from_month, prev_months + 1)` (mặc định 6 tháng gồm các tháng trước) như hiện tại.
  - `month_keys` = key của `from_month`; `month_keys_by_month` = các tháng trend; frames tickets scope theo hợp key các tháng trend (như hiện tại).
  - `current` = metric tháng; retro so tháng trước nếu tháng trước nằm trong trend window (như hiện tại).
  - HTML/Excel/CSV giữ nguyên hành vi; file `<team>-<month>.*`; nhãn "Tháng ...".
- **Range mode**: `to_month is not None` (kể cả `from_month == to_month`).
  - Scope kỳ = mọi tháng `months_between(from_month, to_month)` inclusive (gồm cả tháng không có CSV).
  - Trend = đúng các tháng trong kỳ; `month_keys_by_month` cho từng tháng trong kỳ; `month_keys` = hợp key các tháng trong kỳ (dedupe); frames tickets scope theo hợp key các tháng trong kỳ; ticket_comments scope theo tickets.
  - `current` = metric tổng hợp trên toàn kỳ, biên `[đầu from_month, đầu tháng sau to_month)` UTC:
    - PR: `_pr_metrics(prs, pr_comments, start, end, size)`.
    - Comment: `_comment_metrics(pr_comments, ticket_comments, start, end)`.
    - Ticket: `_ticket_metrics(period_tickets, ticket_comments, links, prs, in_list=len(month_keys), start, end, OPEN_LONG_DAYS, size)` với `period_tickets = tickets[tickets["key"].isin(month_keys)]`. Completion rate = ticket done đóng trong kỳ / số key danh sách kỳ (dedupe); lead time cho ticket đóng trong kỳ; open_too_long tính tới `end`.
  - `trend` = mỗi tháng trong kỳ chạy `metrics_for(ym)` như cũ.
  - `retro`: `prev=None` → chỉ rule tuyệt đối (completion < 80%, unclassified > 30%).
  - `examples`, `repeated`: comment `created` trong `[start, end)`.
  - `prev_months` bị bỏ qua.
- Validation trong `build_team_report`: format `YYYY-MM` sai hoặc `from_month > to_month` → raise `ValueError`.

### Report dict

- Thêm `"from_month"`, `"to_month"` (scope kỳ; single: cả hai = tháng; range: from/to) và `"months"` = danh sách tháng trend (cũ → mới).
- Bỏ `"month"`; mọi nơi dùng `report["month"]` chuyển sang `from_month`/`to_month`.
- `"month_keys"` = scope kỳ (single: tháng; range: hợp kỳ); `"month_keys_by_month"` = trend months (single: 6 tháng; range: kỳ).
- Các key khác giữ nguyên: `team`, `current`, `trend`, `retro`, `examples`, `repeated`, `links`, `frames`.

### Chọn kỳ mặc định và CLI

- `metrics/config.py` thêm:

```python
def available_months(team: str, teams_dir="teams") -> list[str]
```

quét `teams_dir/<team>/tickets-YYYY-MM.csv`, regex tên file `^tickets-(\d{4}-\d{2})\.csv$`, trả list sorted unique; file/thư mục không khớp bỏ qua; không có file → `[]`.

- `report.py`:
  - `--month` (default `os.getenv("MONTH") or None`): báo cáo 1 tháng → `build_team_report(team, month)`.
  - `--from-month` (default `os.getenv("FROM_MONTH") or None`), `--to-month` (default `os.getenv("TO_MONTH") or None`): kỳ range.
  - `--month` kết hợp `--from-month` hoặc `--to-month` → `parser.error`.
  - Không có tháng nào: `months = available_months(team, args.teams_dir)`; `from = months[0]` nếu có, else tháng hiện tại (`YYYY-MM`); `to = months[-1]` nếu có, else `from`; gọi range mode (from == to vẫn là range mode).
  - Chỉ `--from-month`: `from = giá trị`; `to = months[-1]` nếu có, else `from`.
  - Chỉ `--to-month`: `to = giá trị`; `from = months[0]` nếu có, else `to`.
  - Validate format `YYYY-MM` (regex) và `from <= to`; sai → `parser.error` (exit non-zero).
  - In summary: from == to → `Team: ... — Tháng: <month>`; else `Team: ... — Kỳ: <from> – <to>`.
- Tên file:
  - suffix = `from_month` nếu `from == to`, ngược lại `f"{from_month}_{to_month}"`.
  - `write_html_report` mặc định `reports/<team>-<suffix>.html`; `write_excel_report` mặc định `reports/<team>-<suffix>.xlsx`; `filename` truyền tay vẫn ưu tiên.
  - Processed CSV giữ nguyên tên file (`tickets.csv`, ...); nội dung là frames của lần chạy.

### HTML report

- `_render_html` lấy `from_month`/`to_month` từ report; period label:
  - single-month mode (và range có from == to): VI `Tháng {from}`, EN `Month {from}`.
  - range (from != to): VI `Kỳ {from} – {to}`, EN `Period {from} – {to}`.
  - Đặt `vi_period`/`en_period` theo hai dòng trên để dùng cho `<title>`, `<html>` và JS.
- `<html ... data-team data-from-month data-to-month data-period-vi data-period-en>`; bỏ `data-month`. JS `applyLang` đặt `document.title` từ template VI `Biên bản retro: {team}, {period}` / EN `Retro report: {team}, {period}`, với `period` lấy từ `data-period-vi`/`data-period-en` theo ngôn ngữ; `<title>` server render dùng `vi_period`.
- Masthead meta: from == to dùng key `meta.month` hiện có (`Month {month}` / `Tháng {month}`, `month = from_month`); range dùng key mới `meta.period` (EN `Period {from} – {to}`, VI default `Kỳ {from} – {to}`, vals `from`/`to`).
- Bảng chi tiết: ticket lọc theo `report["month_keys"]` (scope kỳ); PR lọc `created`/`merged_at` trong `[đầu from_month, đầu tháng sau to_month)`.
- Wording ("kỳ"/"period") áp dụng cho **cả** single-month lẫn range (copy dùng chung, không rẽ nhánh theo chế độ); header/title vẫn giữ "Tháng"/"Month" khi from == to. Các nhãn đổi "tháng" → "kỳ" (VI), "this month" → "this period" (EN); giữ "theo tháng"/"by month" ở trend/chart/cột tháng:
  - `hero.cap`: `Tỷ lệ hoàn thành ticket trong kỳ` / `Ticket completion rate this period`.
  - `hero.detail`: `{closed}/{total} ticket trong danh sách kỳ đã đóng` / `{closed}/{total} tickets from the period's list closed`.
  - repeated lead: `... nhóm lặp lại trong kỳ này ...` / `this period`; `repeated.empty`: `Chưa có comment lặp lại trong kỳ này.` / `No repeated comments this period.`
  - `ov.in_list`: `Ticket trong danh sách kỳ` / `Tickets in the period's list`; `ov.closed`: `Ticket đóng trong kỳ` / `Tickets closed this period`; `ov.pr_opened`: `PR mở trong kỳ` / `PRs opened this period`; `ov.pr_merged`: `PR merge trong kỳ` / `PRs merged this period`.
  - `retro.empty`: `Không có điểm nổi bật tự động trong kỳ này.` / `No automatic highlights this period.`
- Trend section giữ nguyên, dùng `trend` list.
- `metrics/report.py::_retro_points`: dòng tuyệt đối thành `Tỷ lệ hoàn thành ticket trong kỳ dưới 80%.` (dùng chung cả hai chế độ); cập nhật key tương ứng trong `RETRO_EN`. Hai dòng so sánh giữ `tháng trước` / `last month` (chỉ xuất hiện ở single-month mode).

### Excel report

- Default filename dùng suffix như HTML.
- Bounds kỳ `[đầu from_month, đầu tháng sau to_month)` dùng cho `_pr_ticket_rows` (Sheet 4) và `_month_comment_items` (Sheet 5/6), thay cho `_month_bounds(report["month"])`.
- Sheet 1 `1 Ticket`: ticket có `key` ∈ `report["month_keys"]` (union kỳ; single: tháng).
- Sheet 2 `2 Ticket theo tháng`: các tháng `trend` (single: 6 tháng như cũ; range: các tháng trong kỳ), dùng `month_keys_by_month` tương ứng.
- Sheet 3 `3 Nhật ký comment`: comment của ticket trong `month_keys`, mọi ngày như cũ.
- Sheet 4 `4 PR x Ticket`: PR active trong biên kỳ.
- Sheet 5 `5 Comment` / Sheet 6 crosstab: comment trong biên kỳ có nhãn; tổng khớp.
- Không đổi tên sheet/header/table/safety.

### Config

- `metrics/config.py`: thêm `available_months` (mô tả ở trên).

### Demo

- `make_demo_data.py` không đổi logic; demo 12 tháng sinh bằng `--months 12` (đủ `2026-01..2026-12`). Không đổi code demo.

### Docs

- `README.md`: mục chạy báo cáo mô tả `--from-month`/`--to-month`, `--month`, mặc định toàn bộ data, tên file kỳ vs tháng; mô tả HTML/Excel theo kỳ; cập nhật bảng env nếu có.
- `CLAUDE.md`: CLI flags, chữ ký/hai chế độ `build_team_report`, report dict keys, default range, quy tắc suffix tên file.

## Thay đổi file

- `metrics/config.py`: `available_months`.
- `metrics/report.py`: `build_team_report` range mode, report fields, validation, `_retro_points` wording.
- `report.py`: CLI flags, default range resolution, validation, print.
- `metrics/html_report.py`: period fields/labels, attrs/JS title, bounds.
- `metrics/excel_report.py`: period bounds, filename suffix.
- Tests: `tests/test_config.py`, `tests/test_report.py`, `tests/test_html_report.py`, `tests/test_excel_report.py`, `tests/test_report_cli.py`.
- `README.md`, `CLAUDE.md`.

## Test plan

- `available_months`: sorted theo tên, bỏ file không khớp, thư mục thiếu → `[]`.
- Single-month mode: toàn bộ test hiện có pass (trend 6 tháng, `from_month == to_month`, tên file `<team>-<month>.*`).
- Range mode `build_team_report`: fixture 2–3 tháng có ticket/PR/comment:
  - `from_month`, `to_month`, `months`; `month_keys` union; `month_keys_by_month` từng tháng; frames scope hợp kỳ.
  - `current` tổng hợp: PR opened/merged trong kỳ, comment counts trong kỳ, `in_list` union, `closed_in_month` chỉ ticket đóng trong kỳ, completion rate; trend có đúng các tháng kỳ.
  - `examples`/`repeated` lấy comment trong biên kỳ; retro range không có dòng so sánh "tháng trước".
- HTML range: file `<team>-from_to.html`; nhãn kỳ; bảng chi tiết gồm ticket/PR cả 2 tháng, không lọt ngoài kỳ; single-month vẫn `<team>-<month>.html`.
- Excel range: file `<team>-from_to.xlsx`; Sheet 1 union ticket kỳ; Sheet 2 các tháng kỳ; Sheet 4 PR trong kỳ; Sheet 5/6 comment trong kỳ, tổng khớp; single-month giữ hành vi cũ.
- CLI: `--from-month`/`--to-month` ra file kỳ (dùng fixture copy có 2 tháng CSV); không cờ → default dải tháng từ CSV (`<team>-from_to.*` nếu >1 tháng, `<team>-month.*` nếu 1 tháng); `--month` vẫn ra file tháng; `--month` kết hợp from/to, format sai, from > to → exit non-zero.
- Full suite + chạy demo 12 tháng cho team-a.

## Phần để builder tự quyết

- Vị trí helper `period_bounds`/`period_suffix` (có thể lặp nhỏ trong html/excel như `_month_bounds` hiện tại hoặc gom vào module chung).
- Cách encode period label vào data attribute/JS (miễn title đổi đúng theo ngôn ngữ và escape an toàn).
- Câu chữ VI/EN ngoài các chuỗi đã liệt kê (có thể tinh chỉnh miễn giữ nghĩa "kỳ"/period và không đổi nghĩa các nhãn khác).
