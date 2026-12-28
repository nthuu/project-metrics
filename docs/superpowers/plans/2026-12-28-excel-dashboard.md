# Dashboard chart cho báo cáo Excel Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Thêm sheet đầu tiên `1 Tổng quan` vào file Excel `reports/<team>-<suffix>.xlsx` với 5 chart Excel native theo tháng (performance ticket/PR/thời gian xử lý, comment blocker/major, comment lặp lại), bảng số liệu theo tháng và bảng top 10 comment lặp lại × tháng; bỏ sheet `3 Nhật ký comment` trùng dữ liệu.

**Architecture:** `metrics/report.py` thêm `report["repeated_by_month"]` (gom nhóm comment lặp lại trên toàn cửa sổ `trend`, đếm theo tháng). `metrics/excel_report.py` dựng lại 6 sheet: `_write_dashboard` ghi tiêu đề, bảng tháng + bảng lặp lại, rồi gắn 5 chart native openpyxl (`BarChart`/`LineChart`) tham chiếu trực tiếp bảng tháng; các sheet còn lại đổi số thứ tự, bỏ `3 Nhật ký comment`. Không thêm dependency, không đổi HTML/`report["repeated"]`.

**Tech Stack:** Python 3.12+, pandas, openpyxl (`BarChart`, `LineChart`, `Reference`, Excel Table), pytest.

**Spec:** `docs/superpowers/specs/2026-12-28-excel-dashboard-design.md`

## Global Constraints

- Không dùng LLM/API ngoài, không thêm dependency mới; không đổi HTML report, `report["repeated"]`, metric hiện có, fetch/raw schema.
- Workbook đúng 6 sheet theo thứ tự: `1 Tổng quan`, `2 Ticket`, `3 Ticket theo tháng`, `4 PR x Ticket`, `5 Comment`, `6 Phân loại comment`. Không còn sheet `3 Nhật ký comment`. Tên Excel Table: `Table1Monthly`, `Table1Repeated`, `Table2Ticket`, `Table3TicketByMonth`, `Table4PRTicket`, `Table5Comments`, `Table6CommentClass`.
- Sheet `1 Tổng quan`: A1 = `Tổng quan team <team> — <kỳ>` với `<kỳ>` = `Tháng <from>` khi `from == to`, ngược lại `Kỳ <from> – <to>`. Nếu `from_month == to_month` và `len(trend months) > 1`, A2 = `Cửa sổ xu hướng: <tháng đầu> – <tháng cuối> (N tháng)`; không thì A2 để trống.
- Các tháng của dashboard = `[t["month"] for t in report["trend"]]` (cũ → mới), đúng cửa sổ của sheet `3 Ticket theo tháng` (kỳ báo cáo hoặc cửa sổ xu hướng 6 tháng ở chế độ 1 tháng).
- Không có cột tác giả / assignee / reporter ở bất kỳ sheet/ô/chart nào. Không dùng công thức Excel (mọi giá trị tính sẵn trong Python).
- Mọi chuỗi ghi vào ô đi qua `_clean_value` + ép `data_type = "s"` khi bắt đầu bằng `CSV_FORMULA_PREFIXES` (`=`, `+`, `-`, `@`, `\t`, `\r` trong `metrics/normalize.py`); loại ký tự điều khiển XML; cắt chuỗi > 32767 ký tự.
- Giá trị thiếu (`None`/`NaN`) là ô trống. Số đếm là `int` (kể cả 0); tỷ lệ lưu phân số float với number format `0.0%` (cột `Tỷ lệ hoàn thành` = cột 4, `Tỷ lệ blocker/major` = cột 15 của bảng tháng); median giữ giá trị `report` đã làm tròn.
- Bảng tháng luôn là Excel Table `Table1Monthly` (18 cột, bắt đầu ở cột A, ít nhất 1 dòng vì `trend` luôn có tháng). Bảng top lặp lại: có dòng → Excel Table `Table1Repeated`; không dòng → chỉ header + `ws.auto_filter` trên hàng header, không tạo Table.
- Chạy test: trên checkout macOS hiện tại `.venv` là venv Windows (không chạy được), dùng `uv run --python 3.13 --with pytest --with pandas --with pyyaml --with python-dotenv --with requests --with openpyxl python -m pytest ...`; trên máy Windows dùng `.venv/Scripts/python -m pytest ...`. Các lệnh dưới viết `python -m pytest` — thay `python` bằng lệnh tương ứng.

## Review Focus

1. Nội dung comment lặp lại bắt đầu bằng ký tự công thức (`=`, `+`, `-`, `@`) phải lưu dạng text, không thành formula — test ở Task 2 (`test_sheet1_dashboard_repeated_body_text_safety`).
2. Nội dung lặp lại chứa `<script>`, ký tự điều khiển hoặc chuỗi > 32767 ký tự không làm hỏng workbook — test ở Task 2 (`test_sheet1_dashboard_repeated_body_text_safety`).
3. Report rỗng/không comment: bảng tháng vẫn có dòng 0/trống, 5 chart vẫn tạo, bảng lặp lại header-only không Table, không crash — test ở Task 2 (`test_workbook_sheets_empty_report_and_no_people_columns`) và Task 3 (`test_empty_report_dashboard_still_has_five_charts`).
4. Cùng một comment lặp 1 lần mỗi tháng (không lặp trong nội bộ tháng) vẫn tính do gom cả cửa sổ; chế độ `--month` dùng cửa sổ xu hướng còn `report["repeated"]` giữ scope kỳ báo cáo — test ở Task 1 (`test_repeated_by_month_uses_trend_window_in_single_month_mode`).
5. Sheet/table cũ không còn, tên sheet/table mới duy nhất & đúng thứ tự, workbook mở lại bằng openpyxl được, không có header chứa author/assignee/reporter kể cả header tháng động — test ở Task 2 (`SHEET_NAMES`, `test_workbook_sheets_empty_report_and_no_people_columns`).

---

### Task 0: Commit design doc và plan

**Files:**
- Add: `docs/superpowers/specs/2026-12-28-excel-dashboard-design.md`
- Add: `docs/superpowers/plans/2026-12-28-excel-dashboard.md`

- [ ] **Step 1: Commit hai tài liệu**

```bash
git add docs/superpowers/specs/2026-12-28-excel-dashboard-design.md docs/superpowers/plans/2026-12-28-excel-dashboard.md
git commit -m "docs: add Excel dashboard design and implementation plan"
```

---

### Task 1: `repeated_by_month` trong `metrics/report.py`

**Files:**
- Modify: `metrics/report.py`
- Test: `tests/test_report.py`

**Interfaces:**
- Consumes: `_repeated_comments` hiện có, `frames["pr_comments"]`, `frames["ticket_comments"]` (đã lọc bot + scope), `trend` months.
- Produces: key top-level `report["repeated_by_month"]`:
  ```python
  {
      "months": list[str],                 # = [t["month"] for t in trend]
      "by_month": {ym: {"comment_count": int, "group_count": int}, ...},  # đủ mọi ym
      "items": [                           # top 10 nhóm lặp, sort (-count, body.casefold())
          {"body": str, "label": str, "count": int,
           "pr_count": int, "ticket_count": int,
           "by_month": {ym: int, ...}},    # đủ mọi ym, 0 nếu không có
      ],
      "comment_count": int,                # tổng mọi nhóm lặp trong cửa sổ
      "group_count": int,                  # tổng số nhóm lặp trong cửa sổ (không chỉ top 10)
      "min_count": 2,
  }
  ```
- Helper nội bộ: `_group_comments(pr_comments, ticket_comments, start, end)` → `dict[normalized_body, {"body", "label", "count", "pr_count", "ticket_count", "by_month": dict[ym, int]}]`; `_repeated_comments_by_month(pr_comments, ticket_comments, months, min_count=2, limit=10) -> dict`.
- `report["repeated"]` và `_repeated_comments(pr_comments, ticket_comments, start, end, min_count=2, limit=10)` giữ nguyên output (items cùng 5 key `body/label/count/pr_count/ticket_count`, không có `by_month`).

- [ ] **Step 1: Viết test**

Thêm vào `tests/test_report.py`:

```python
def test_report_repeated_by_month_range(tmp_path):
    def pr(number):
        return {"source": "github", "repo": "o/r", "number": number, "title": f"PR {number}",
                "branch": f"b{number}", "author": "alice", "state": "open",
                "created": "2026-01-02T00:00:00Z"}

    pr_comments = [
        ("must fix", "2026-01-10T00:00:00Z", "bob"),
        ("Must  Fix", "2026-02-10T00:00:00Z", "bob"),
        ("must fix", "2026-02-20T00:00:00Z", "bob"),
        ("must fix", "2026-03-05T00:00:00Z", "bob"),
        ("LGTM", "2026-01-11T00:00:00Z", "bob"),
        ("LGTM", "2026-01-12T00:00:00Z", "bob"),
        ("unique note", "2026-01-13T00:00:00Z", "bob"),
        ("must fix", "2025-12-31T00:00:00Z", "bob"),
        ("must fix", "2026-04-01T00:00:00Z", "bob"),
        ("must fix", "2026-02-11T00:00:00Z", "dependabot[bot]"),
        ("", "2026-02-12T00:00:00Z", "bob"),
    ]
    github = {
        "prs": [pr(i) for i in range(1, len(pr_comments) + 1)],
        "pr_comments": [
            {"source": "github", "repo": "o/r", "pr_number": i, "kind": "review_comment",
             "author": author, "created": created, "body": body}
            for i, (body, created, author) in enumerate(pr_comments, start=1)
        ],
    }
    jira = {
        "tickets": [{"source": "jira", "key": "J-1", "project": "J", "type": "Story",
                     "status": "Open", "status_category": "open",
                     "created": "2026-01-01T00:00:00Z",
                     "updated": "2026-01-01T00:00:00Z", "closed": None}],
        "ticket_comments": [
            {"source": "jira", "ticket_key": "J-1", "author": "alice",
             "created": "2026-03-01T00:00:00Z", "body": "must fix"},
        ],
    }
    rep = _report(
        tmp_path, month="2026-01", to_month="2026-03",
        months={"2026-01": ["J-1"], "2026-02": ["J-1"], "2026-03": ["J-1"]},
        github=github, jira=jira,
    )
    out = rep["repeated_by_month"]
    assert out["months"] == ["2026-01", "2026-02", "2026-03"]
    assert out["min_count"] == 2
    assert out["group_count"] == 2
    assert out["comment_count"] == 7
    assert out["by_month"] == {
        "2026-01": {"comment_count": 3, "group_count": 2},
        "2026-02": {"comment_count": 2, "group_count": 1},
        "2026-03": {"comment_count": 2, "group_count": 1},
    }
    assert out["items"] == [
        {"body": "must fix", "label": "blocker", "count": 5,
         "pr_count": 4, "ticket_count": 1,
         "by_month": {"2026-01": 1, "2026-02": 2, "2026-03": 2}},
        {"body": "LGTM", "label": "praise", "count": 2,
         "pr_count": 2, "ticket_count": 0,
         "by_month": {"2026-01": 2, "2026-02": 0, "2026-03": 0}},
    ]


def test_repeated_by_month_uses_trend_window_in_single_month_mode(tmp_path):
    github = {
        "prs": [{"source": "github", "repo": "o/r", "number": 1, "title": "PR 1",
                 "branch": "p1", "author": "alice", "state": "open",
                 "created": "2026-02-01T00:00:00Z"}],
        "pr_comments": [
            {"source": "github", "repo": "o/r", "pr_number": 1, "kind": "review_comment",
             "author": "bob", "created": "2026-02-10T00:00:00Z", "body": "must fix"},
            {"source": "github", "repo": "o/r", "pr_number": 1, "kind": "review_comment",
             "author": "bob", "created": "2026-03-10T00:00:00Z", "body": "must fix"},
        ],
    }
    rep = _report(
        tmp_path, month="2026-03", prev_months=1,
        months={"2026-02": [], "2026-03": []}, github=github,
    )
    assert rep["months"] == ["2026-02", "2026-03"]
    assert rep["repeated"]["group_count"] == 0
    out = rep["repeated_by_month"]
    assert out["months"] == ["2026-02", "2026-03"]
    assert out["group_count"] == 1
    assert out["comment_count"] == 2
    assert out["by_month"] == {
        "2026-02": {"comment_count": 1, "group_count": 1},
        "2026-03": {"comment_count": 1, "group_count": 1},
    }
    assert out["items"][0]["by_month"] == {"2026-02": 1, "2026-03": 1}


def test_repeated_by_month_limits_items_but_counts_all_groups(tmp_path):
    bodies = []
    for i in range(11):
        bodies.extend([f"issue {i:02d}", f"issue {i:02d}"])
    github = {
        "prs": [{"source": "github", "repo": "o/r", "number": 1, "title": "PR 1",
                 "branch": "p1", "author": "alice", "state": "open",
                 "created": "2026-01-01T00:00:00Z"}],
        "pr_comments": [
            {"source": "github", "repo": "o/r", "pr_number": 1, "kind": "review_comment",
             "author": "bob",
             "created": f"2026-01-02T00:{i:02d}:00Z", "body": body}
            for i, body in enumerate(bodies)
        ],
    }
    rep = _report(tmp_path, months={"2026-01": []}, github=github)
    out = rep["repeated_by_month"]
    assert out["group_count"] == 11
    assert out["comment_count"] == 22
    assert len(out["items"]) == 10
    assert [item["body"] for item in out["items"]] == [f"issue {i:02d}" for i in range(10)]
    assert out["by_month"]["2026-01"] == {"comment_count": 22, "group_count": 11}
```

- [ ] **Step 2: Chạy test để xác nhận fail**

Run: `python -m pytest tests/test_report.py::test_report_repeated_by_month_range tests/test_report.py::test_repeated_by_month_uses_trend_window_in_single_month_mode tests/test_report.py::test_repeated_by_month_limits_items_but_counts_all_groups -v`
Expected: FAIL với `KeyError: 'repeated_by_month'`.

- [ ] **Step 3: Implement trong `metrics/report.py`**

Tách phần gom nhóm của `_repeated_comments` thành `_group_comments`:
- Duyệt `("pr", pr_comments)`, `("ticket", ticket_comments)` như hiện có; mask `label.notna() & created.notna() & (created >= start) & (created < end)`.
- `text = " ".join(str(row["body"] or "").split())`, `key = text.casefold()`, bỏ `not key`.
- Group mới: `{"body": text, "label": row["label"], "count": 0, "pr_count": 0, "ticket_count": 0, "by_month": {}}`; mỗi lần gặp `g["count"] += 1`, `g[f"{kind}_count"] += 1`, `ym = row["created"].strftime("%Y-%m")`, `g["by_month"][ym] = g["by_month"].get(ym, 0) + 1`.
- `_repeated_comments` giữ nguyên hành vi: dùng `_group_comments`, lọc `count >= min_count`, sort `(-count, body.casefold())`, trả items chỉ với 5 key cũ (`body, label, count, pr_count, ticket_count`), `comment_count`, `group_count`, `min_count`.
- Thêm `_repeated_comments_by_month(pr_comments, ticket_comments, months, min_count=2, limit=10)`: nếu `months` rỗng trả shape rỗng (`months: []`, `by_month: {}`, `items: []`, `comment_count: 0`, `group_count: 0`, `min_count`); ngược lại `start, _ = _month_bounds(months[0])`, `_, end = _month_bounds(months[-1])`, gọi `_group_comments(pr_comments, ticket_comments, start, end)`, lọc `dup` như trên, khởi tạo `by_month = {ym: {"comment_count": 0, "group_count": 0} for ym in months}`, cộng cho từng nhóm `dup` theo `by_month` của nhóm (chỉ cộng tháng có count > 0 vào `group_count`), build `items = dup[:limit]` với `by_month = {ym: g["by_month"].get(ym, 0) for ym in months}`, `comment_count = sum(g["count"] for g in dup)`, `group_count = len(dup)`, `months = list(months)`.
- Trong `build_team_report`, sau khi có `trend`:
  ```python
  month_list = [t["month"] for t in trend]
  ...
  "repeated_by_month": _repeated_comments_by_month(pr_comments, ticket_comments, month_list),
  ```
  đặt cùng chỗ với `"repeated"` trong dict trả về. Không đổi `"repeated"`/`s`/`e` hiện có.

- [ ] **Step 4: Chạy test để xác nhận pass**

Run: `python -m pytest tests/test_report.py -v`
Expected: PASS toàn bộ `tests/test_report.py` (kể cả `test_report_repeated_comments` cũ).

- [ ] **Step 5: Commit**

```bash
git add metrics/report.py tests/test_report.py
git commit -m "feat: add per-month repeated comment stats to report"
```

---

### Task 2: Sheet `1 Tổng quan` (bảng tháng + bảng top lặp lại), bỏ `3 Nhật ký comment`, đánh số lại sheet

**Files:**
- Modify: `metrics/excel_report.py`
- Test: `tests/test_excel_report.py`

**Interfaces:**
- Consumes: `report["trend"]`, `report["repeated_by_month"]` (shape ở Task 1), `report["team"]`, `report["from_month"]`, `report["to_month"]`, `report["months"]`.
- Produces:
  - `HEADERS_MONTHLY` (18 header đúng bảng dưới), `HEADERS_REPEATED_BASE = ["Nội dung", "Nhãn nội dung", "Tổng", "Trên PR", "Trên ticket"]`.
  - `_monthly_rows(report) -> list[list]`, `_repeated_headers(report) -> list[str]`, `_repeated_rows(report) -> list[list]`.
  - `_write_dashboard(wb, report)` tạo sheet `1 Tổng quan` (Task 3 sẽ gọi thêm `_add_dashboard_charts` bên trong).
  - `write_excel_report(report, out_dir="reports", filename=None) -> Path` giữ signature; sheet/table mới: order + names như Global Constraints.
  - Bỏ `HEADERS_LOG`, `_comment_log_rows` khỏi module.

Bảng tháng (`Table1Monthly`, 18 cột, bắt đầu cột A):

| # | Header | Nguồn |
|---|---|---|
| 1 | `Tháng` | `t["month"]` |
| 2 | `Ticket trong danh sách` | `t["tickets"]["in_list"]` |
| 3 | `Ticket đóng` | `t["tickets"]["closed_in_month"]` |
| 4 | `Tỷ lệ hoàn thành` | `t["tickets"]["completion_rate"]` (format `0.0%`) |
| 5 | `Ticket đóng / người` | `t["tickets"]["closed_per_member"]` |
| 6 | `PR mở` | `t["pr"]["opened"]` |
| 7 | `PR merge` | `t["pr"]["merged"]` |
| 8 | `PR merge / người` | `t["pr"]["merged_per_member"]` |
| 9 | `Merge PR trung vị (giờ)` | `t["pr"]["median_merge_hours"]` |
| 10 | `Review đầu tiên trung vị (giờ)` | `t["pr"]["median_first_review_hours"]` |
| 11 | `Lead time ticket trung vị (ngày)` | `t["tickets"]["median_lead_days"]` |
| 12 | `Ticket đến PR merge trung vị (ngày)` | `t["tickets"]["median_ticket_to_merge_days"]` |
| 13 | `Comment blocker` | `t["comments"]["counts"]["blocker"]` |
| 14 | `Comment major` | `t["comments"]["counts"]["major"]` |
| 15 | `Tỷ lệ blocker/major` | `t["comments"]["blocker_major_ratio"]` (format `0.0%`) |
| 16 | `Tổng comment` | `t["comments"]["total"]` |
| 17 | `Comment lặp lại` | `repeated_by_month["by_month"][ym]["comment_count"]` |
| 18 | `Số nhóm lặp lại` | `repeated_by_month["by_month"][ym]["group_count"]` |

Bảng top lặp lại (`Table1Repeated`): header = `HEADERS_REPEATED_BASE + months` (months từ `repeated_by_month["months"]`); mỗi dòng từ `repeated_by_month["items"]` (tối đa 10 item report đã đưa): `[body, label, count, pr_count, ticket_count, *[item["by_month"].get(ym, 0) for ym in months]]`. Nếu `repeated_by_month.get("group_count", 0) > 10`, ghi chú dưới bảng (cột A, dòng ngay sau dòng dữ liệu cuối): `Chỉ hiển thị 10 nhóm lặp lại nhiều nhất; tổng số nhóm lặp lại trong từng tháng xem cột 'Số nhóm lặp lại'.`

- [ ] **Step 1: Viết test — cập nhật constant/helper và các test hiện có**

Trong `tests/test_excel_report.py`:

- Thêm hằng/helper (đặt cạnh `HEADERS_TICKET`/`_rows`):
  ```python
  from openpyxl.utils import get_column_letter
  from openpyxl.utils.cell import range_boundaries

  HEADERS_MONTHLY = [
      "Tháng", "Ticket trong danh sách", "Ticket đóng", "Tỷ lệ hoàn thành",
      "Ticket đóng / người", "PR mở", "PR merge", "PR merge / người",
      "Merge PR trung vị (giờ)", "Review đầu tiên trung vị (giờ)",
      "Lead time ticket trung vị (ngày)", "Ticket đến PR merge trung vị (ngày)",
      "Comment blocker", "Comment major", "Tỷ lệ blocker/major", "Tổng comment",
      "Comment lặp lại", "Số nhóm lặp lại",
  ]
  HEADERS_REPEATED_BASE = ["Nội dung", "Nhãn nội dung", "Tổng", "Trên PR", "Trên ticket"]
  SHEET_NAMES = [
      "1 Tổng quan", "2 Ticket", "3 Ticket theo tháng", "4 PR x Ticket",
      "5 Comment", "6 Phân loại comment",
  ]

  def _table_contents(ws, table_name):
      min_col, min_row, max_col, max_row = range_boundaries(ws.tables[table_name].ref)
      headers = [ws.cell(min_row, c).value for c in range(min_col, max_col + 1)]
      rows = [[ws.cell(r, c).value for c in range(min_col, max_col + 1)]
              for r in range(min_row + 1, max_row + 1)]
      return headers, rows

  def _find_row(ws, values):
      for idx, row in enumerate(ws.iter_rows(values_only=True), start=1):
          if list(row[:len(values)]) == list(values):
              return idx
      return None
  ```
- `test_write_excel_report_sheet1_tickets`: `ws = wb["2 Ticket"]`, `assert "Table2Ticket" in ws.tables`, `ws.tables["Table2Ticket"].ref == "A1:P3"`; thêm `assert wb.sheetnames == SHEET_NAMES`.
- `test_write_excel_report_path_and_empty_sheet`: `ws = wb["2 Ticket"]` (các assert còn lại giữ nguyên).
- `test_sheet1_formula_like_title_is_text`: `ws = wb["2 Ticket"]`.
- `test_sheet2_active_tickets_by_month`: `ws = wb["3 Ticket theo tháng"]`, `ws.tables["Table3TicketByMonth"].ref == "A1:G7"`.
- `test_sheet3_ticket_comment_log_and_sheet4_pr_pairs`: đổi tên thành `test_sheet4_pr_ticket_pairs`; xoá hằng `HEADERS_LOG`, xoá toàn bộ block `ws3`/`Table3CommentLog`; giữ nguyên assert `ws4 = wb["4 PR x Ticket"]`.
- `test_sheet5_comments_and_sheet6_crosstab`: dùng `SHEET_NAMES` mới (assert `wb.sheetnames == SHEET_NAMES` giữ nguyên).
- `ALL_HEADERS` còn:
  ```python
  ALL_HEADERS = {
      "2 Ticket": HEADERS_TICKET,
      "3 Ticket theo tháng": HEADERS_ACTIVE,
      "4 PR x Ticket": HEADERS_PR,
      "5 Comment": HEADERS_COMMENT,
      "6 Phân loại comment": HEADERS_CROSSTAB,
  }
  ```
- `test_workbook_sheets_empty_report_and_no_people_columns`: viết lại phần đầu & cuối:
  ```python
  def test_workbook_sheets_empty_report_and_no_people_columns(tmp_path):
      rep = _report(tmp_path, months={"2026-01": []})
      wb = load_workbook(write_excel_report(rep, tmp_path / "reports"))
      assert wb.sheetnames == SHEET_NAMES
      for name in ("2 Ticket", "3 Ticket theo tháng", "4 PR x Ticket", "5 Comment"):
          ws = wb[name]
          assert _headers(ws) == ALL_HEADERS[name]
          assert ws.max_row == 1
          assert len(ws.tables) == 0
      ws6 = wb["6 Phân loại comment"]
      assert _headers(ws6) == HEADERS_CROSSTAB
      assert _rows(ws6) == [[label] + [0] * 8 for label in LABELS] + [["Tổng"] + [0] * 8]
      assert len(ws6.tables) == 0

      ws1 = wb["1 Tổng quan"]
      assert ws1["A1"].value == "Tổng quan team t — Tháng 2026-01"
      assert ws1["A2"].value == "Cửa sổ xu hướng: 2025-08 – 2026-01 (6 tháng)"
      monthly_headers, monthly_rows = _table_contents(ws1, "Table1Monthly")
      assert monthly_headers == HEADERS_MONTHLY
      assert len(monthly_rows) == 6
      assert [r[0] for r in monthly_rows] == [
          "2025-08", "2025-09", "2025-10", "2025-11", "2025-12", "2026-01",
      ]
      assert all(r[1] == 0 and r[2] == 0 and r[16] == 0 and r[17] == 0 for r in monthly_rows)
      trend_months = [r[0] for r in monthly_rows]
      repeated_headers = HEADERS_REPEATED_BASE + trend_months
      assert "Table1Repeated" not in ws1.tables
      hdr_row = _find_row(ws1, repeated_headers)
      assert hdr_row is not None
      assert ws1.auto_filter.ref == (
          f"A{hdr_row}:{get_column_letter(len(repeated_headers))}{hdr_row}"
      )
      all_header_lists = [HEADERS_MONTHLY, repeated_headers, *ALL_HEADERS.values()]
      for headers in all_header_lists:
          for header in headers:
              low = header.lower()
              assert not any(word in low for word in ("author", "tác giả", "assignee", "reporter"))
  ```
- `test_untrusted_text_control_chars_and_cell_limits`: đổi `wb["1 Ticket"]` → `wb["2 Ticket"]`; giữ `ws5 = wb["5 Comment"]` và assert cuối.
- `test_excel_range_report_covers_period`: bỏ assert sheet 3 cũ; đổi sang:
  ```python
  assert [r[0] for r in _rows(wb["2 Ticket"])] == ["J-1", "J-2"]
  assert [r[:2] for r in _rows(wb["3 Ticket theo tháng"])] == [
      ["2026-01", "J-1"], ["2026-02", "J-2"],
  ]
  assert [r[7] for r in _rows(wb["4 PR x Ticket"])] == ["J-1", "J-2"]
  assert len(_rows(wb["5 Comment"])) == 4
  assert _rows(wb["6 Phân loại comment"])[-1][-1] == 4
  ws1 = wb["1 Tổng quan"]
  _, monthly_rows = _table_contents(ws1, "Table1Monthly")
  assert [r[0] for r in monthly_rows] == ["2026-01", "2026-02"]
  rep_headers, _ = _table_contents(ws1, "Table1Repeated")
  assert rep_headers[-2:] == ["2026-01", "2026-02"]
  ```

- [ ] **Step 2: Thêm fixture và test mới cho dashboard**

Thêm vào `tests/test_excel_report.py`:

```python
def _dashboard_report(tmp_path):
    github = {
        "prs": [
            {"source": "github", "repo": "o/r", "number": 1, "title": "J-1 fix",
             "branch": "j-1", "author": "alice", "state": "closed",
             "created": "2026-01-02T00:00:00Z", "merged_at": "2026-01-02T12:00:00Z",
             "closed_at": "2026-01-02T12:00:00Z"},
            {"source": "github", "repo": "o/r", "number": 2, "title": "J-2 fix",
             "branch": "j-2", "author": "alice", "state": "closed",
             "created": "2026-02-02T00:00:00Z", "merged_at": "2026-02-03T00:00:00Z",
             "closed_at": "2026-02-03T00:00:00Z"},
        ],
        "pr_comments": [
            {"source": "github", "repo": "o/r", "pr_number": 1, "kind": "review_comment",
             "author": "bob", "created": "2026-01-02T02:00:00Z", "body": "must fix"},
            {"source": "github", "repo": "o/r", "pr_number": 1, "kind": "review_comment",
             "author": "bob", "created": "2026-01-03T02:00:00Z", "body": "LGTM"},
            {"source": "github", "repo": "o/r", "pr_number": 1, "kind": "review_comment",
             "author": "bob", "created": "2026-01-04T02:00:00Z", "body": "LGTM"},
            {"source": "github", "repo": "o/r", "pr_number": 2, "kind": "review_comment",
             "author": "bob", "created": "2026-02-02T02:00:00Z", "body": "must fix"},
            {"source": "github", "repo": "o/r", "pr_number": 2, "kind": "review_comment",
             "author": "bob", "created": "2026-02-02T03:00:00Z", "body": "minor: rename"},
        ],
    }
    jira = {
        "tickets": [
            {"source": "jira", "key": "J-1", "project": "J", "title": "Fix login",
             "status": "Done", "status_category": "done", "type": "Story",
             "created": "2026-01-01T00:00:00Z", "updated": "2026-01-05T00:00:00Z",
             "closed": "2026-01-05T00:00:00Z"},
            {"source": "jira", "key": "J-2", "project": "J", "title": "Fix logout",
             "status": "Open", "status_category": "open", "type": "Story",
             "created": "2026-02-01T00:00:00Z", "updated": "2026-02-01T00:00:00Z",
             "closed": None},
        ],
        "ticket_comments": [
            {"source": "jira", "ticket_key": "J-1", "author": "a",
             "created": "2026-01-02T01:00:00Z", "body": "見積を更新しました"},
            {"source": "jira", "ticket_key": "J-2", "author": "a",
             "created": "2026-02-02T01:00:00Z", "body": "実装しました"},
        ],
    }
    return _report(
        tmp_path, month="2026-01", to_month="2026-02",
        months={"2026-01": ["J-1"], "2026-02": ["J-2"]},
        github=github, jira=jira,
    )


def test_sheet1_dashboard_monthly_summary_and_repeated_tables(tmp_path):
    rep = _dashboard_report(tmp_path)
    wb = load_workbook(write_excel_report(rep, tmp_path / "reports"))
    ws = wb["1 Tổng quan"]
    assert ws["A1"].value == "Tổng quan team t — Kỳ 2026-01 – 2026-02"
    assert ws["A2"].value in (None, "")
    headers, rows = _table_contents(ws, "Table1Monthly")
    assert headers == HEADERS_MONTHLY
    assert rows == [
        ["2026-01", 1, 1, 1.0, 1.0, 1, 1, 1.0, 12.0, 2.0, 4.0, 1.5, 1, 0, 0.25, 4, 3, 2],
        ["2026-02", 1, 0, 0.0, 0.0, 1, 1, 1.0, 24.0, 2.0, None, 2.0, 1, 0, 0.3333, 3, 1, 1],
    ]
    min_col, min_row, _, _ = range_boundaries(ws.tables["Table1Monthly"].ref)
    assert ws.cell(min_row + 1, min_col + 3).number_format == "0.0%"
    assert ws.cell(min_row + 1, min_col + 14).number_format == "0.0%"
    rep_headers, rep_rows = _table_contents(ws, "Table1Repeated")
    assert rep_headers == HEADERS_REPEATED_BASE + ["2026-01", "2026-02"]
    assert rep_rows == [
        ["LGTM", "praise", 2, 2, 0, 2, 0],
        ["must fix", "blocker", 2, 2, 0, 1, 1],
    ]


def test_sheet1_dashboard_top10_note_when_more_groups(tmp_path):
    bodies = []
    for i in range(11):
        bodies.extend([f"issue {i:02d}", f"issue {i:02d}"])
    jira = {
        "tickets": [{"source": "jira", "key": "J-1", "project": "J", "type": "Story",
                     "title": "T", "status": "Open", "status_category": "open",
                     "created": "2026-01-01T00:00:00Z",
                     "updated": "2026-01-01T00:00:00Z", "closed": None}],
        "ticket_comments": [
            {"source": "jira", "ticket_key": "J-1", "author": "a",
             "created": f"2026-01-02T00:{i:02d}:00Z", "body": body}
            for i, body in enumerate(bodies)
        ],
    }
    rep = _report(tmp_path, months={"2026-01": ["J-1"]}, jira=jira)
    wb = load_workbook(write_excel_report(rep, tmp_path / "reports"))
    ws = wb["1 Tổng quan"]
    rep_headers, rep_rows = _table_contents(ws, "Table1Repeated")
    assert rep_headers == HEADERS_REPEATED_BASE + [
        "2025-08", "2025-09", "2025-10", "2025-11", "2025-12", "2026-01",
    ]
    assert len(rep_rows) == 10
    assert [r[0] for r in rep_rows] == [f"issue {i:02d}" for i in range(10)]
    note = ("Chỉ hiển thị 10 nhóm lặp lại nhiều nhất; tổng số nhóm lặp lại trong "
            "từng tháng xem cột 'Số nhóm lặp lại'.")
    assert note in [c.value for row in ws.iter_rows() for c in row]
    _, rows = _table_contents(ws, "Table1Monthly")
    last = rows[-1]
    assert last[0] == "2026-01" and last[16] == 22 and last[17] == 11


def test_sheet1_dashboard_repeated_body_text_safety(tmp_path):
    long_body = "x" * 40000
    bodies = ["=cmd()", "<script>alert(1)</script>", "bad\x00char", long_body]
    comments = []
    for i, body in enumerate(bodies):
        for j in range(2):
            comments.append({
                "source": "jira", "ticket_key": "J-1", "author": "a",
                "created": f"2026-01-02T0{i}:0{j}:00Z", "body": body,
            })
    jira = {
        "tickets": [{"source": "jira", "key": "J-1", "project": "J", "type": "Story",
                     "title": "T", "status": "Open", "status_category": "open",
                     "created": "2026-01-01T00:00:00Z",
                     "updated": "2026-01-01T00:00:00Z", "closed": None}],
        "ticket_comments": comments,
    }
    rep = _report(tmp_path, months={"2026-01": ["J-1"]}, jira=jira)
    wb = load_workbook(write_excel_report(rep, tmp_path / "reports"))
    ws = wb["1 Tổng quan"]
    _, rows = _table_contents(ws, "Table1Repeated")
    by_val = {r[0]: r for r in rows}
    assert by_val["=cmd()"][1] == "unclassified"
    assert "<script>alert(1)</script>" in by_val
    assert "badchar" in by_val
    assert "x" * 32767 in by_val
    cmd_cells = [c for row in ws.iter_rows() for c in row if c.value == "=cmd()"]
    assert cmd_cells and all(c.data_type == "s" for c in cmd_cells)
    assert all(c.data_type != "f" for s in wb.worksheets for row in s.iter_rows() for c in row)
```

- [ ] **Step 3: Chạy test để xác nhận fail**

Run: `python -m pytest tests/test_excel_report.py -q`
Expected: FAIL (thiếu sheet `1 Tổng quan`, sai `sheetnames`, thiếu Table/constant).

- [ ] **Step 4: Implement trong `metrics/excel_report.py`**

- Thêm `HEADERS_MONTHLY`, `HEADERS_REPEATED_BASE`; xoá `HEADERS_LOG`, `_comment_log_rows`.
- Thêm `_monthly_rows(report)`, `_repeated_headers(report)`, `_repeated_rows(report)` theo đúng bảng trên; dùng `.get(...)` an toàn cho `repeated_by_month`/`trend` (thiếu key → 0/trống). `_repeated_headers` lấy months từ `repeated_by_month["months"]` fallback `[t["month"] for t in report.get("trend") or []]`.
- Refactor phần ghi bảng của `_write_sheet` thành helper dùng lại được tại hàng/cột bất kỳ (ví dụ `_write_table(ws, headers, rows, header_row, start_col=1, table_name=None, make_table=True, number_formats=None, widths=None) -> next_row`): giữ nguyên logic `_clean_value`, ép text khi bắt đầu bằng `CSV_FORMULA_PREFIXES`, font/fill header, Table `TableStyleMedium9` + sọc, header-only → `ws.auto_filter.ref` trên hàng header, datetime `yyyy-mm-dd hh:mm`, wrap top, độ rộng cột. `_write_sheet` gọi helper ở hàng 1, giữ `ws.freeze_panes = "A2"` cho các sheet dữ liệu.
- Implement `_write_dashboard(wb, report)`:
  - `ws = wb.create_sheet(title="1 Tổng quan")`, không freeze.
  - A1 đúng title; A2 note nếu `from_month == to_month` và `len(months) > 1` (fonts: title đậm/lớn, note italic/xám — kiểu do builder chọn).
  - Dành vùng trên cho 5 chart (Task 3). Sau vùng chart: heading `Bảng số liệu theo tháng` (cột A), rồi bảng tháng bắt đầu cột A, `header_row` kế đó, Table `Table1Monthly`, `number_formats` cho cột 4 & 15 (`D`, `O`) là `0.0%`. Data rows luôn ≥ 1.
  - Cách bảng tháng ít nhất 1 dòng trống: heading `Top 10 comment lặp lại theo tháng` (cột A), rồi header + rows bảng lặp lại (`HEADERS_REPEATED_BASE + months`), `table_name="Table1Repeated"` khi có rows; khi không có rows dùng header-only + auto_filter. Nếu `report.get("repeated_by_month", {}).get("group_count", 0) > 10`, ghi chú đúng text ở cột A ngay dưới bảng.
  - Với dashboard: đặt width cột tối đa ~18 và bật wrap cho header để bảng/chart gọn (chi tiết do builder).
  - Gọi `_write_dashboard` đầu tiên trong `write_excel_report`, sau đó các sheet `2 Ticket` (`Table2Ticket`), `3 Ticket theo tháng` (`Table3TicketByMonth`), `4 PR x Ticket` (`Table4PRTicket`), `5 Comment` (`Table5Comments`), `6 Phân loại comment` (`Table6CommentClass`, `make_table=bool(comment_rows)`).

- [ ] **Step 5: Chạy test để xác nhận pass**

Run: `python -m pytest tests/test_excel_report.py -v`
Expected: PASS toàn bộ file.

- [ ] **Step 6: Commit**

```bash
git add metrics/excel_report.py tests/test_excel_report.py
git commit -m "feat: add overview sheet with monthly tables to Excel report"
```

---

### Task 3: 5 chart Excel native trên sheet `1 Tổng quan`

**Files:**
- Modify: `metrics/excel_report.py`
- Test: `tests/test_excel_report.py`

**Interfaces:**
- Consumes: `Table1Monthly` (18 cột, cột A = Tháng; B..R theo đúng thứ tự bảng Task 2), `WS title = "1 Tổng quan"`.
- Produces: `_add_dashboard_charts(ws)` (gọi cuối `_write_dashboard`) tạo đúng 5 chart native neo phía trên 2 bảng, đọc dải ô từ `range_boundaries(ws.tables["Table1Monthly"].ref)`.

Chart titles và series (series name tự lấy từ header bảng tháng qua `titles_from_data=True`; categories = cột A các dòng dữ liệu):

| Chart | Title | Loại | Cột dữ liệu |
|---|---|---|---|
| 1 | `Ticket theo tháng` | combo: clustered column + line trục phụ | B, C (cột), D (đường, `0%` axis) |
| 2 | `PR theo tháng` | combo: clustered column + line trục phụ | F, G (cột), I (đường) |
| 3 | `Thời gian xử lý trung vị theo tháng` | line chart | K, L |
| 4 | `Comment blocker/major theo tháng` | stacked column | M, N |
| 5 | `Comment lặp lại theo tháng` | combo: clustered column + line trục phụ | Q (cột), R (đường) |

- [ ] **Step 1: Viết test**

Thêm `import zipfile` đầu `tests/test_excel_report.py` và các test:

```python
def test_sheet1_dashboard_has_five_native_charts(tmp_path):
    rep = _dashboard_report(tmp_path)
    path = write_excel_report(rep, tmp_path / "reports")
    wb = load_workbook(path)
    ws = wb["1 Tổng quan"]
    assert len(ws._charts) == 5
    min_col, min_row, max_col, max_row = range_boundaries(ws.tables["Table1Monthly"].ref)
    first, last = min_row + 1, max_row
    with zipfile.ZipFile(path) as z:
        names = sorted(
            n for n in z.namelist()
            if n.startswith("xl/charts/chart") and n.endswith(".xml")
        )
        assert len(names) == 5
        xmls = [z.read(n).decode("utf-8") for n in names]

    def chart_xml(title):
        hits = [x for x in xmls if f"<a:t>{title}</a:t>" in x]
        assert len(hits) == 1, title
        return hits[0]

    sheet = "'1 Tổng quan'"

    def col_range(col):
        return f"{sheet}!${col}${first}:${col}${last}"

    c1 = chart_xml("Ticket theo tháng")
    assert "<barChart" in c1 and "<lineChart" in c1 and c1.count("<valAx") >= 2
    for col in ("A", "B", "C", "D"):
        assert col_range(col) in c1

    c2 = chart_xml("PR theo tháng")
    assert "<barChart" in c2 and "<lineChart" in c2 and c2.count("<valAx") >= 2
    for col in ("A", "F", "G", "I"):
        assert col_range(col) in c2

    c3 = chart_xml("Thời gian xử lý trung vị theo tháng")
    assert "<lineChart" in c3 and "<barChart" not in c3
    for col in ("A", "K", "L"):
        assert col_range(col) in c3

    c4 = chart_xml("Comment blocker/major theo tháng")
    assert "<barChart" in c4 and "<lineChart" not in c4
    assert 'grouping val="stacked"' in c4
    for col in ("A", "M", "N"):
        assert col_range(col) in c4

    c5 = chart_xml("Comment lặp lại theo tháng")
    assert "<barChart" in c5 and "<lineChart" in c5 and c5.count("<valAx") >= 2
    for col in ("A", "Q", "R"):
        assert col_range(col) in c5


def test_empty_report_dashboard_still_has_five_charts(tmp_path):
    rep = _report(tmp_path, months={"2026-01": []})
    path = write_excel_report(rep, tmp_path / "reports")
    wb = load_workbook(path)
    assert len(wb["1 Tổng quan"]._charts) == 5
    with zipfile.ZipFile(path) as z:
        charts = [
            n for n in z.namelist()
            if n.startswith("xl/charts/chart") and n.endswith(".xml")
        ]
    assert len(charts) == 5
```

- [ ] **Step 2: Chạy test để xác nhận fail**

Run: `python -m pytest tests/test_excel_report.py::test_sheet1_dashboard_has_five_native_charts tests/test_excel_report.py::test_empty_report_dashboard_still_has_five_charts -v`
Expected: FAIL (`len(ws._charts) == 0`, thiếu XML chart).

- [ ] **Step 3: Implement `_add_dashboard_charts(ws)` trong `metrics/excel_report.py`**

Dùng `from openpyxl.chart import BarChart, LineChart, Reference` và `range_boundaries`:
- Lấy `min_col, header_row, max_col, max_row = range_boundaries(ws.tables["Table1Monthly"].ref)`; `cats = Reference(ws, min_col=1, min_row=header_row + 1, max_row=max_row)`.
- Helper nội bộ tạo chart bar (cột `min_col..max_col` header range `min_row=header_row`) với `add_data(Reference(ws, min_col=..., min_row=header_row, max_row=max_row), titles_from_data=True)`, `set_categories(cats)`, `title`.
- Combo (chart 1, 2, 5): thêm `LineChart` cho cột đường (single column, `titles_from_data=True`), `line.y_axis.axId = 200`, `line.y_axis.crosses = "max"`; chart 1 đặt `line.y_axis.numFmt = "0%"`; `bar += line`.
- Chart 3: `LineChart` với `Reference(ws, min_col=11, max_col=12, min_row=header_row, max_row=max_row)`, titles_from_data, set_categories.
- Chart 4: `BarChart` cột M,N; `chart.grouping = "stacked"`, `chart.overlap = 100`.
- Đặt `chart.title = title`; có thể đặt axis title/legend gridlines/colors theo palette HTML (đỏ #c0392b cho blocker, xanh cho series khác, v.v. — builder chọn), đảm bảo legend hiển thị; không đặt data labels bắt buộc.
- Neo cả 5 chart vào vùng trống phía trên bảng tháng (grid 2 cột, ví dụ các ô hàng 4/20/36 cột A/H tùy layout; không đè lên 2 bảng/dòng tiêu đề); gọi `_add_dashboard_charts(ws)` ở cuối `_write_dashboard`.
- Blanks trong bảng tháng để mặc định gap (openpyxl mặc định `dispBlanksAs=gap`).

- [ ] **Step 4: Chạy test để xác nhận pass**

Run: `python -m pytest tests/test_excel_report.py -v`
Expected: PASS toàn bộ file.

- [ ] **Step 5: Commit**

```bash
git add metrics/excel_report.py tests/test_excel_report.py
git commit -m "feat: add native charts to Excel overview sheet"
```

---

### Task 4: Cập nhật tài liệu và kiểm tra end-to-end

**Files:**
- Modify: `README.md`, `CLAUDE.md`

- [ ] **Step 1: Cập nhật `README.md`**

- Mục "3. Báo cáo HTML và Excel": thay đoạn mô tả Excel 6 sheet bằng:
  - 6 sheet: `1 Tổng quan` (dashboard: 5 chart Excel native theo tháng — Ticket, PR, thời gian xử lý trung vị, Comment blocker/major, Comment lặp lại — kèm bảng số liệu theo tháng và bảng top 10 comment lặp lại × từng tháng), `2 Ticket`, `3 Ticket theo tháng`, `4 PR x Ticket`, `5 Comment`, `6 Phân loại comment`.
  - Nói rõ sheet `Nhật ký comment` cũ đã bỏ vì dữ liệu nằm trong `5 Comment` (có thêm nhãn + phase).
  - Giữ câu: bảng dữ liệu là Excel Table; không có cột tác giả/assignee/reporter; giờ UTC.
- Mục "Cách đọc số liệu": thêm bullet comment lặp lại theo tháng (`repeated_by_month`): gom nhóm trên toàn cửa sổ tháng của `trend`, ≥2 lần, chuẩn hóa hoa/thường + khoảng trắng; đếm số lần/số nhóm theo tháng; chế độ `--month` dùng cửa sổ 6 tháng xu hướng còn `report["repeated"]` giữ scope kỳ báo cáo.
- Mục "Cấu trúc": sửa dòng `metrics/excel_report.py # ...` thành mô tả Excel 6 sheet + dashboard 5 chart native.
- Dòng `Design:` thêm `docs/superpowers/specs/2026-12-28-excel-dashboard-design.md`.

- [ ] **Step 2: Cập nhật `CLAUDE.md`**

- Dòng mô tả `report.py`/Excel: đổi danh sách sheet thành 6 sheet mới (`1 Tổng quan` dashboard 5 chart native + bảng tháng + top 10 comment lặp lại × tháng; `2 Ticket`, `3 Ticket theo tháng`, `4 PR x Ticket`, `5 Comment`, `6 Phân loại comment`).
- Mô tả `build_team_report` return: thêm `repeated_by_month` (shape: `months`, `by_month`, `items`, `comment_count`, `group_count`, `min_count`).
- Đoạn `metrics/excel_report.py` ở cuối: cập nhật mô tả dashboard/chart native/Excel Table và tests; bỏ câu "6 sheets ... `3 Nhật ký comment`".
- Cập nhật câu test `tests/test_excel_report.py` đang pin: thêm dashboard tables + chart native + bỏ sheet 3.

- [ ] **Step 3: Chạy full suite**

Run: `python -m pytest -q`
Expected: toàn bộ test PASS (số test > 106; không có fail/skip lỗi).

- [ ] **Step 4: Chạy demo end-to-end và kiểm tra file xlsx**

```bash
python make_demo_data.py --out /tmp/pm-demo --teams 2 --months 3 --seed 42 --end-month 2026-03
DATA_DIR=/tmp/pm-demo/raw TEAMS_PATH=/tmp/pm-demo/teams.yml TEAMS_DIR=/tmp/pm-demo/teams \
  PROCESSED_DIR=/tmp/pm-demo/processed REPORTS_DIR=/tmp/pm-demo/reports \
  python report.py --team team-1 --month 2026-03
python - <<'PY'
import zipfile
from openpyxl import load_workbook
p = "/tmp/pm-demo/reports/team-1-2026-03.xlsx"
wb = load_workbook(p)
assert wb.sheetnames == [
    "1 Tổng quan", "2 Ticket", "3 Ticket theo tháng", "4 PR x Ticket",
    "5 Comment", "6 Phân loại comment",
], wb.sheetnames
assert len(wb["1 Tổng quan"]._charts) == 5
with zipfile.ZipFile(p) as z:
    charts = [n for n in z.namelist() if n.startswith("xl/charts/chart") and n.endswith(".xml")]
assert len(charts) == 5, charts
print("demo xlsx OK:", wb.sheetnames, len(charts), "charts")
PY
```

Expected: report.py thoát 0, in `Excel: /tmp/pm-demo/reports/team-1-2026-03.xlsx`; snippet in `demo xlsx OK: [...] 5 charts`.

- [ ] **Step 5: Commit**

```bash
git add README.md CLAUDE.md
git commit -m "docs: document Excel overview dashboard and monthly repeated stats"
```
