# Báo cáo Excel cho manager Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `report.py` sinh thêm file `reports/<team>-<YYYY-MM>.xlsx` gồm 6 sheet (mỗi sheet một Excel Table) cho manager theo dõi tiến độ theo tháng, kèm phân loại phase comment bằng keyword JP+EN.

**Architecture:** `metrics/classify.py` thêm `PHASES`/`PHASE_KEYWORDS`/`classify_phase` và gắn cột `phase` vào comment frame trong `filter_comments`. `metrics/report.py` trả thêm `month_keys_by_month` và `links`. Module mới `metrics/excel_report.py` dựng 6 bảng từ `report` và ghi workbook bằng openpyxl (Excel Table, freeze, format, chặn formula injection). `report.py` gọi `write_excel_report` cạnh CSV/HTML.

**Tech Stack:** Python 3.12+, pandas, openpyxl (dependency mới duy nhất), pytest.

**Spec:** `docs/superpowers/specs/2026-12-28-excel-report-design.md`

## Global Constraints

- Không dùng LLM/API ngoài; phase phân loại bằng keyword rule local.
- Mỗi team + tháng một file `reports/<team>-<YYYY-MM>.xlsx`; 6 sheet đúng thứ tự: `1 Ticket`, `2 Ticket theo tháng`, `3 Nhật ký comment`, `4 PR x Ticket`, `5 Comment`, `6 Phân loại comment`.
- Không có cột tác giả / assignee / reporter ở bất kỳ sheet nào.
- Mọi timestamp là UTC; ô Excel là datetime naive UTC, header có `(UTC)`, number format `yyyy-mm-dd hh:mm`.
- Giá trị thiếu (`None`, `NaN`, `NaT`, chuỗi rỗng) là ô trống (`None`), không ghi `"None"`/`"nan"`. Số là number, không phải text. Điểm độ khó và lead time làm tròn 2 chữ số.
- Chuỗi bắt đầu bằng `=`, `+`, `-`, `@`, `\t`, `\r` (`CSV_FORMULA_PREFIXES` trong `metrics/normalize.py`) phải lưu dạng text, không phải formula. Loại ký tự điều khiển không hợp lệ XML; cắt chuỗi > 32767 ký tự.
- Không thay đổi HTML report, metric hiện có, fetch/raw schema. `report.py` chỉ import hàm public từ module metrics.
- Chạy test: trên checkout macOS hiện tại `.venv` là venv Windows (không chạy được), dùng `uv run --python 3.13 --with pytest --with pandas --with pyyaml --with python-dotenv --with requests --with openpyxl python -m pytest ...`; trên máy Windows dùng `.venv/Scripts/python -m pytest ...`. Các lệnh dưới viết `python -m pytest` — thay `python` bằng lệnh tương ứng.

## Review Focus

1. Text bắt đầu bằng ký tự công thức (`=`, `+`, `-`, `@`) hoặc chứa `<script>` phải lưu dạng text, không thành formula/không lỗi — Task 3 (title Sheet 1) và Task 6 (comment body Sheet 5).
2. Ký tự điều khiển không hợp lệ XML và chuỗi > 32767 ký tự từ API không làm hỏng file — Task 6.
3. Dữ liệu thiếu (`None`/NaN/NaT/chuỗi rỗng) để ô trống, không lộ `"None"`/`"nan"` — Task 3 (Points/Đóng lúc/Lead time trống) và Task 5 (body rỗng ở Sheet 3 thành ô trống).
4. Report rỗng (không ticket/PR/comment) vẫn ra workbook 6 sheet hợp lệ, Sheet 6 toàn 0, không tạo Excel Table rỗng — Task 6.
5. PR không có ticket hoặc trỏ ticket không có record vẫn giữ dòng với cột ticket trống, không crash — Task 5.

---

### Task 0: Commit design doc và plan

**Files:**
- Add: `docs/superpowers/specs/2026-12-28-excel-report-design.md`
- Add: `docs/superpowers/plans/2026-12-28-excel-report.md`

- [ ] **Step 1: Commit hai tài liệu**

```bash
git add docs/superpowers/specs/2026-12-28-excel-report-design.md docs/superpowers/plans/2026-12-28-excel-report.md
git commit -m "docs: add Excel report design and implementation plan"
```

---

### Task 1: Phân loại phase trong `metrics/classify.py`

**Files:**
- Modify: `metrics/classify.py`
- Test: `tests/test_classify.py`

**Interfaces:**
- Consumes: `_match`, `_KEYWORDS`-style matching hiện có trong `metrics/classify.py`.
- Produces:
  - `PHASES: list[str] = ["investigation", "estimation", "design", "implementation", "test", "release"]`
  - `PHASE_UNKNOWN = "unknown"`
  - `PHASE_KEYWORDS: dict[str, list[str]]` (thứ tự key = thứ tự ưu tiên; bảng keyword đúng như spec)
  - `classify_phase(body: str) -> str | None`
  - `filter_comments(df)` trả thêm cột `phase` (cùng hàng với `label`; rỗng/emoji → `None`).

- [ ] **Step 1: Viết test**

Thêm vào `tests/test_classify.py`:

```python
def test_classify_phase_each_phase_japanese_and_english():
    from metrics.classify import classify_phase

    cases = {
        "investigation": ["Please investigate the root cause", "調査結果を共有します"],
        "estimation": ["Need an estimate by Friday", "見積を更新しました"],
        "design": ["Update the API design", "設計書を確認してください"],
        "implementation": ["Implemented the change", "実装しました"],
        "test": ["unit test passed", "テスト完了です"],
        "release": ["ready for release", "本番デプロイの準備"],
    }
    for phase, bodies in cases.items():
        for body in bodies:
            assert classify_phase(body) == phase


def test_classify_phase_priority_unknown_and_empty():
    from metrics.classify import classify_phase

    assert classify_phase("テストの設計") == "design"  # design ưu tiên trước test
    assert classify_phase("Please take a look") == "unknown"
    assert classify_phase("   ") is None
    assert classify_phase("👍") is None


def test_filter_comments_adds_phase_independent_of_label():
    from metrics.classify import filter_comments

    df = pd.DataFrame({
        "author": ["alice", "bob", "carol"],
        "body": ["minor: design doc", "実装しました", ""],
    })
    out = filter_comments(df)
    assert list(out["label"][:2]) == ["minor", "unclassified"]
    assert list(out["phase"][:2]) == ["design", "implementation"]
    assert pd.isna(out["label"].iloc[2]) and pd.isna(out["phase"].iloc[2])
```

- [ ] **Step 2: Chạy test để xác nhận fail**

Run: `python -m pytest tests/test_classify.py::test_classify_phase_each_phase_japanese_and_english -v`
Expected: FAIL with `ImportError: cannot import name 'classify_phase'`

- [ ] **Step 3: Implement trong `metrics/classify.py`**

Thêm sau `KEYWORDS`:
- `PHASES`, `PHASE_UNKNOWN`, `PHASE_KEYWORDS` đúng bảng keyword trong spec (mục "Phân loại phase").
- `classify_phase(body: str) -> str | None`: nếu `not re.search(r"\w", text)` → `None`; lower text; duyệt `PHASE_KEYWORDS.items()` theo thứ tự, phase đầu tiên có `any(_match(lower, kw) for kw in keywords)` → phase; hết → `PHASE_UNKNOWN`.
- Trong `filter_comments`: sau khi gán `label`, gán `out["phase"] = out["body"].fillna("").map(classify_phase)`; nhánh `df.empty` thêm `out["phase"] = pd.Series(dtype="object")` cạnh `label`.

- [ ] **Step 4: Chạy test để xác nhận pass**

Run: `python -m pytest tests/test_classify.py -v`
Expected: PASS toàn bộ file (gồm các test cũ).

- [ ] **Step 5: Commit**

```bash
git add metrics/classify.py tests/test_classify.py
git commit -m "feat: classify comment phase by keyword rules"
```

---

### Task 2: `build_team_report` trả thêm `month_keys_by_month` và `links`

**Files:**
- Modify: `metrics/report.py`
- Test: `tests/test_report.py`

**Interfaces:**
- Consumes: `month_keys` (dict ym → set), `links` (DataFrame từ `link_prs_to_tickets`) đã có trong `build_team_report`.
- Produces: `build_team_report(...)` trả thêm 2 key top-level:
  - `"month_keys_by_month": dict[str, set[str]]` cho mọi tháng trong `trend` (copy set).
  - `"links": pd.DataFrame` với cột `ticket_key`, `pr_source`, `repo`, `number`.
  - Giữ nguyên các key cũ; `frames` vẫn đúng 4 key.

- [ ] **Step 1: Viết test**

Thêm vào `tests/test_report.py`:

```python
def test_report_exposes_month_keys_by_month_and_links(tmp_path):
    github = {
        "prs": [{
            "source": "github", "repo": "o/r", "number": 1, "title": "J-2 fix",
            "branch": "j-2", "author": "alice", "state": "open",
            "created": "2026-01-02T00:00:00Z", "merged_at": None,
        }],
        "pr_comments": [],
    }
    jira = {
        "tickets": [
            {"source": "jira", "key": "J-1", "project": "J", "title": "T1",
             "status": "Done", "status_category": "done", "type": "Story",
             "created": "2025-12-01T00:00:00Z", "updated": "2025-12-02T00:00:00Z",
             "closed": "2025-12-02T00:00:00Z"},
            {"source": "jira", "key": "J-2", "project": "J", "title": "T2",
             "status": "Open", "status_category": "open", "type": "Story",
             "created": "2026-01-02T00:00:00Z", "updated": "2026-01-02T00:00:00Z",
             "closed": None},
        ],
        "ticket_comments": [{
            "source": "jira", "ticket_key": "J-1", "author": "a",
            "created": "2026-01-02T00:00:00Z", "body": "実装しました",
        }],
    }
    rep = _report(
        tmp_path, prev_months=1,
        months={"2025-12": ["J-1"], "2026-01": ["J-1"]},
        github=github, jira=jira,
    )
    assert rep["month_keys"] == {"J-1", "J-2"}
    assert rep["month_keys_by_month"] == {"2025-12": {"J-1"}, "2026-01": {"J-1", "J-2"}}
    assert list(rep["links"].columns) == ["ticket_key", "pr_source", "repo", "number"]
    assert list(rep["links"]["ticket_key"]) == ["J-2"]
    assert list(rep["frames"]["ticket_comments"]["phase"]) == ["implementation"]
```

- [ ] **Step 2: Chạy test để xác nhận fail**

Run: `python -m pytest tests/test_report.py::test_report_exposes_month_keys_by_month_and_links -v`
Expected: FAIL with `KeyError: 'month_keys_by_month'`

- [ ] **Step 3: Sửa `metrics/report.py`**

Trong dict return của `build_team_report` (cạnh `"month_keys": month_keys.get(year_month, set())`), thêm:

```python
"month_keys_by_month": {ym: set(keys) for ym, keys in month_keys.items()},
"links": links,
```

- [ ] **Step 4: Chạy test để xác nhận pass**

Run: `python -m pytest tests/test_report.py -v`
Expected: PASS toàn bộ file (gồm test cũ).

- [ ] **Step 5: Commit**

```bash
git add metrics/report.py tests/test_report.py
git commit -m "feat: expose month keys and PR links in team report"
```

---

### Task 3: `metrics/excel_report.py` — lõi ghi workbook + Sheet 1 `1 Ticket`

**Files:**
- Create: `metrics/excel_report.py`
- Modify: `requirements.txt` (thêm `openpyxl`)
- Test: `tests/test_excel_report.py`

**Interfaces:**
- Consumes: `report` dict với `team`, `month`, `month_keys`, `frames` (`tickets`, `pr_comments`, `ticket_comments`, `prs`), `links`, `month_keys_by_month`, `trend`; `CSV_FORMULA_PREFIXES` từ `metrics/normalize.py`.
- Produces: `write_excel_report(report: dict, out_dir="reports", filename: str | None = None) -> Path` — tạo `out_dir` nếu chưa có, ghi `filename or f"{report['team']}-{report['month']}.xlsx"`, trả `Path`.
- Sheet `1 Ticket`, Excel Table `Table1Ticket`, header: `Key`, `Nguồn`, `Loại`, `Tiêu đề`, `Status`, `Priority`, `Points`, `Tạo lúc (UTC)`, `Cập nhật lúc (UTC)`, `Đóng lúc (UTC)`, `Lead time (ngày)`, `Độ khó`, `Điểm độ khó`, `Số comment`, `Comment blocker/major`, `Số PR liên kết`.

- [ ] **Step 1: Viết test**

Tạo `tests/test_excel_report.py`:

```python
import datetime as dt

from openpyxl import load_workbook

from metrics.excel_report import write_excel_report
from tests.test_report import _report

HEADERS_TICKET = [
    "Key", "Nguồn", "Loại", "Tiêu đề", "Status", "Priority", "Points",
    "Tạo lúc (UTC)", "Cập nhật lúc (UTC)", "Đóng lúc (UTC)", "Lead time (ngày)",
    "Độ khó", "Điểm độ khó", "Số comment", "Comment blocker/major", "Số PR liên kết",
]


def _headers(ws):
    return [c.value for c in ws[1]]


def _rows(ws):
    return [[c.value for c in row] for row in ws.iter_rows(min_row=2)]


def _sheet1_report(tmp_path, title="Fix login"):
    github = {
        "prs": [{
            "source": "github", "repo": "o/r", "number": 1, "title": "J-1 fix",
            "description": "", "branch": "j-1", "author": "alice", "state": "closed",
            "created": "2026-01-02T00:00:00Z", "merged_at": "2026-01-02T12:00:00Z",
            "closed_at": "2026-01-02T12:00:00Z", "reviewers": [],
            "files_changed": 2, "additions": 10, "deletions": 20, "commits_count": 1,
        }],
        "pr_comments": [],
    }
    jira = {
        "tickets": [
            {"source": "jira", "key": "J-1", "project": "J", "title": title,
             "status": "Done", "status_category": "done", "type": "Story",
             "priority": "High", "points": 3,
             "created": "2026-01-01T00:00:00Z", "updated": "2026-01-03T00:00:00Z",
             "closed": "2026-01-03T00:00:00Z", "assignee": "alice",
             "reporter": "bob", "labels": []},
            {"source": "jira", "key": "J-2", "project": "J", "title": "Open bug",
             "status": "Open", "status_category": "open", "type": "Bug",
             "priority": "Low", "points": None,
             "created": "2025-12-20T00:00:00Z", "updated": "2025-12-20T00:00:00Z",
             "closed": None, "assignee": "alice", "reporter": "bob", "labels": []},
        ],
        "ticket_comments": [
            {"source": "jira", "ticket_key": "J-1", "author": "alice",
             "created": "2026-01-02T00:00:00Z", "body": "must fix"},
            {"source": "jira", "ticket_key": "J-1", "author": "bob",
             "created": "2026-01-02T01:00:00Z", "body": "LGTM"},
            {"source": "jira", "ticket_key": "J-1", "author": "bob",
             "created": "2026-01-02T02:00:00Z", "body": ""},
            {"source": "jira", "ticket_key": "J-2", "author": "bob",
             "created": "2026-01-05T00:00:00Z", "body": "バグです"},
        ],
    }
    return _report(
        tmp_path, months={"2026-01": ["J-1", "J-2"]}, github=github, jira=jira,
    )


def test_write_excel_report_sheet1_tickets(tmp_path):
    rep = _sheet1_report(tmp_path)
    path = write_excel_report(rep, tmp_path / "reports")
    assert path == tmp_path / "reports" / "t-2026-01.xlsx"

    wb = load_workbook(path)
    assert "1 Ticket" in wb.sheetnames
    ws = wb["1 Ticket"]
    assert _headers(ws) == HEADERS_TICKET
    assert _rows(ws) == [
        ["J-1", "jira", "Story", "Fix login", "Done", "High", 3,
         dt.datetime(2026, 1, 1, 0, 0), dt.datetime(2026, 1, 3, 0, 0),
         dt.datetime(2026, 1, 3, 0, 0), 2.0, "medium", 5.29, 3, 1, 1],
        ["J-2", "jira", "Bug", "Open bug", "Open", "Low", None,
         dt.datetime(2025, 12, 20, 0, 0), dt.datetime(2025, 12, 20, 0, 0),
         None, None, "low", 0.5, 1, 1, 0],
    ]
    assert "Table1Ticket" in ws.tables
    assert ws.tables["Table1Ticket"].ref == "A1:P3"
    assert ws.freeze_panes == "A2"


def test_write_excel_report_path_and_empty_sheet(tmp_path):
    rep = _report(tmp_path, months={"2026-01": []})
    path = write_excel_report(rep, tmp_path / "nested" / "out", filename="custom.xlsx")
    assert path == tmp_path / "nested" / "out" / "custom.xlsx"
    wb = load_workbook(path)
    ws = wb["1 Ticket"]
    assert _headers(ws) == HEADERS_TICKET
    assert ws.max_row == 1
    assert len(ws.tables) == 0
    assert ws.auto_filter.ref == "A1:P1"


def test_sheet1_formula_like_title_is_text(tmp_path):
    rep = _sheet1_report(tmp_path, title="=cmd()")
    wb = load_workbook(write_excel_report(rep, tmp_path / "reports"))
    ws = wb["1 Ticket"]
    cell = ws.cell(row=2, column=4)
    assert cell.value == "=cmd()"
    assert cell.data_type == "s"
    assert all(c.data_type != "f" for row in ws.iter_rows() for c in row)
```

- [ ] **Step 2: Chạy test để xác nhận fail**

Run: `python -m pytest tests/test_excel_report.py::test_write_excel_report_sheet1_tickets -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'metrics.excel_report'`

- [ ] **Step 3: Implement `metrics/excel_report.py` + thêm `openpyxl` vào `requirements.txt`**

Cấu trúc gợi ý (tên helper nội bộ tuỳ ý, miễn hành vi đúng):
- Hằng header từng sheet; helper `_month_bounds(year_month)` (giống `metrics/html_report.py`).
- Helper chuyển giá trị ô:
  - `None`/NaN/NaT/`pd.NA`/chuỗi `""` → `None`.
  - `pd.Timestamp` → `datetime` naive UTC (`tz_convert("UTC").tz_localize(None).to_pydatetime()` nếu có tz; nếu không có tz thì `to_pydatetime()`).
  - numpy scalar → Python scalar (`.item()`).
  - `str`: bỏ ký tự điều khiển bằng `openpyxl.cell.cell.ILLEGAL_CHARACTERS_RE.sub("", s)`, cắt còn tối đa 32767 ký tự.
- Helper ghi một sheet `_write_sheet(wb, title, table_name, headers, rows)`:
  - Tạo sheet (bỏ sheet mặc định của workbook mới); ghi header hàng 1, dữ liệu từ hàng 2.
  - Cell chuỗi bắt đầu bằng prefix trong `CSV_FORMULA_PREFIXES` phải ép lưu dạng text (`cell.data_type = "s"` sau khi gán value, hoặc cách tương đương — test load lại phải thấy `data_type == "s"`).
  - Ô datetime đặt `number_format = "yyyy-mm-dd hh:mm"`.
  - Header in đậm + nền nhạt; wrap text cho cột dài, căn trên; freeze `A2`; độ rộng cột tính từ nội dung (tối thiểu ~10, tối đa ~60; cột `Nội dung` ~80, `Tiêu đề` ~60).
  - Nếu có ≥1 dòng dữ liệu: thêm `openpyxl.worksheet.table.Table(displayName=table_name, ref=f"A1:{last_col}{last_row}")` với `TableStyleInfo(name="TableStyleMedium9", showRowStripes=True, showColumnStripes=False)`.
  - Nếu 0 dòng dữ liệu: không tạo Table; đặt `ws.auto_filter.ref = f"A1:{last_col}1"`.
- `_ticket_rows(report)` cho Sheet 1 (đúng mục "Sheet 1 — `1 Ticket`" trong spec):
  - Lọc `frames["tickets"]` có `key` ∈ `report["month_keys"]`, sắp `key` tăng dần; bỏ key không có record.
  - `Lead time (ngày)` = `(closed - created).total_seconds()/86400` khi cả hai có, `round(..., 2)`, ngược lại `None`.
  - `Điểm độ khó` = `round(difficulty_score, 2)`; `Độ khó` = `difficulty_level`.
  - `Số comment` = số dòng `ticket_comments` cùng `ticket_key` (mọi ngày, kể cả body rỗng); `Comment blocker/major` = số dòng có `label` ∈ {`blocker`, `major`}; `Số PR liên kết` = số dòng `links` cùng `ticket_key`.
- `write_excel_report`: `Workbook()`, gọi `_write_sheet` cho Sheet 1, lưu vào `out_dir`.

- [ ] **Step 4: Chạy test để xác nhận pass**

Run: `python -m pytest tests/test_excel_report.py -v`
Expected: PASS 3 test.

- [ ] **Step 5: Commit**

```bash
git add metrics/excel_report.py requirements.txt tests/test_excel_report.py
git commit -m "feat: add Excel report core with ticket sheet"
```

---

### Task 4: Sheet 2 `2 Ticket theo tháng`

**Files:**
- Modify: `metrics/excel_report.py`
- Test: `tests/test_excel_report.py`

**Interfaces:**
- Consumes: `report["trend"]` (tháng theo thứ tự cũ → mới), `report["month_keys_by_month"]`, `report["frames"]` (`tickets`, `ticket_comments`, `prs`), `report["links"]`.
- Produces: Sheet `2 Ticket theo tháng`, Excel Table `Table2TicketByMonth`, header: `Tháng`, `Key`, `Tiêu đề`, `Status`, `Đóng lúc (UTC)`, `Số comment trong tháng`, `Số PR trong tháng`.

- [ ] **Step 1: Viết test**

Thêm vào `tests/test_excel_report.py`:

```python
HEADERS_ACTIVE = [
    "Tháng", "Key", "Tiêu đề", "Status", "Đóng lúc (UTC)",
    "Số comment trong tháng", "Số PR trong tháng",
]


def test_sheet2_active_tickets_by_month(tmp_path):
    github = {
        "prs": [{
            "source": "github", "repo": "o/r", "number": 1, "title": "J-1 fix",
            "description": "", "branch": "j-1", "author": "alice", "state": "closed",
            "created": "2026-01-02T00:00:00Z", "merged_at": "2026-01-02T12:00:00Z",
            "closed_at": "2026-01-02T12:00:00Z", "reviewers": [],
        }],
        "pr_comments": [],
    }
    tickets = [
        ("J-1", "Carry over", "Done", "done", "2025-12-20T00:00:00Z", "2026-01-03T00:00:00Z"),
        ("J-2", "Dec only", "Done", "done", "2025-12-10T00:00:00Z", "2025-12-20T00:00:00Z"),
        ("J-3", "Jan new", "Open", "open", "2026-01-05T00:00:00Z", None),
        ("J-4", "Comment active", "Open", "open", "2025-11-25T00:00:00Z", None),
    ]
    comments = [
        ("J-1", "2025-12-25T00:00:00Z", "looks good"),
        ("J-1", "2026-01-02T01:00:00Z", "must fix"),
        ("J-2", "2025-12-15T00:00:00Z", "minor"),
        ("J-3", "2026-01-05T00:00:00Z", "bug"),
        ("J-4", "2026-01-10T00:00:00Z", "test"),
    ]
    jira = {
        "tickets": [{
            "source": "jira", "key": key, "project": "J", "title": title,
            "status": status, "status_category": category, "type": "Story",
            "created": created, "updated": closed or created, "closed": closed,
        } for key, title, status, category, created, closed in tickets],
        "ticket_comments": [{
            "source": "jira", "ticket_key": key, "author": "a",
            "created": created, "body": body,
        } for key, created, body in comments],
    }
    rep = _report(
        tmp_path, month="2026-01", prev_months=1,
        months={"2025-12": ["J-1", "J-2", "J-4"], "2026-01": ["J-3"]},
        github=github, jira=jira,
    )
    wb = load_workbook(write_excel_report(rep, tmp_path / "reports"))
    ws = wb["2 Ticket theo tháng"]
    assert _headers(ws) == HEADERS_ACTIVE
    assert _rows(ws) == [
        ["2025-12", "J-1", "Carry over", "Done", None, 1, 0],
        ["2025-12", "J-2", "Dec only", "Done", dt.datetime(2025, 12, 20), 1, 0],
        ["2025-12", "J-4", "Comment active", "Open", None, 0, 0],
        ["2026-01", "J-1", "Carry over", "Done", dt.datetime(2026, 1, 3), 1, 1],
        ["2026-01", "J-3", "Jan new", "Open", None, 1, 0],
        ["2026-01", "J-4", "Comment active", "Open", None, 1, 0],
    ]
    assert ws.tables["Table2TicketByMonth"].ref == "A1:G7"
```

- [ ] **Step 2: Chạy test để xác nhận fail**

Run: `python -m pytest tests/test_excel_report.py::test_sheet2_active_tickets_by_month -v`
Expected: FAIL with `KeyError: '2 Ticket theo tháng'`

- [ ] **Step 3: Implement Sheet 2 trong `metrics/excel_report.py`**

- Thêm helper dựng dòng Sheet 2, gọi `_write_sheet` cho `"2 Ticket theo tháng"` / `"Table2TicketByMonth"` trong `write_excel_report`.
- Tháng = `[t["month"] for t in report.get("trend") or []]` (không hardcode 6).
- Với từng tháng M, biên `[start, end)` UTC:
  - Ticket active trong M nếu: `key` ∈ `month_keys_by_month.get(M, set())`; hoặc ticket `created` trong M; hoặc `closed` trong M; hoặc có ≥1 dòng `ticket_comments` của key với `created` trong M; hoặc có ≥1 PR liên kết (`links` nối `prs` theo `pr_source`/`repo`/`number`) có `created` hoặc `merged_at` trong M.
  - `Số comment trong tháng` = số comment ticket của key có `created` trong M.
  - `Số PR trong tháng` = số PR liên kết (distinct) có `created` hoặc `merged_at` trong M.
  - Chỉ xét ticket có record trong `frames["tickets"]`; sắp theo `Tháng` tăng dần rồi `Key` tăng dần.
- `Tháng` là chuỗi `YYYY-MM`; `Tiêu đề`, `Status`, `Đóng lúc (UTC)` lấy từ record ticket hiện tại.

- [ ] **Step 4: Chạy test để xác nhận pass**

Run: `python -m pytest tests/test_excel_report.py -v`
Expected: PASS 4 test.

- [ ] **Step 5: Commit**

```bash
git add metrics/excel_report.py tests/test_excel_report.py
git commit -m "feat: add active-tickets-by-month sheet to Excel report"
```

---

### Task 5: Sheet 3 `3 Nhật ký comment` và Sheet 4 `4 PR x Ticket`

**Files:**
- Modify: `metrics/excel_report.py`
- Test: `tests/test_excel_report.py`

**Interfaces:**
- Consumes: `report["month_keys"]`, `report["frames"]` (`ticket_comments`, `tickets`, `prs`).
- Produces:
  - Sheet `3 Nhật ký comment`, Table `Table3CommentLog`, header: `Ticket key`, `Nguồn`, `Ngày giờ (UTC)`, `Nội dung`.
  - Sheet `4 PR x Ticket`, Table `Table4PRTicket`, header: `Nguồn`, `Repo`, `Số PR`, `Tiêu đề`, `Trạng thái`, `Tạo lúc (UTC)`, `Merge lúc (UTC)`, `Ticket key`, `Ticket tiêu đề`, `Ticket status`.

- [ ] **Step 1: Viết test**

Thêm vào `tests/test_excel_report.py`:

```python
HEADERS_LOG = ["Ticket key", "Nguồn", "Ngày giờ (UTC)", "Nội dung"]
HEADERS_PR = [
    "Nguồn", "Repo", "Số PR", "Tiêu đề", "Trạng thái", "Tạo lúc (UTC)",
    "Merge lúc (UTC)", "Ticket key", "Ticket tiêu đề", "Ticket status",
]


def test_sheet3_ticket_comment_log_and_sheet4_pr_pairs(tmp_path):
    github = {
        "prs": [
            {"source": "github", "repo": "o/r", "number": 1, "title": "Work J-1 J-2",
             "description": "", "branch": "work-j-1-j-2", "author": "alice",
             "state": "closed", "created": "2026-01-02T00:00:00Z",
             "merged_at": "2026-01-03T00:00:00Z", "closed_at": "2026-01-03T00:00:00Z"},
            {"source": "github", "repo": "o/r", "number": 2, "title": "Chore",
             "description": "", "branch": "chore", "author": "alice",
             "state": "open", "created": "2026-01-05T00:00:00Z", "merged_at": None},
            {"source": "github", "repo": "o/r", "number": 3, "title": "Late J-2",
             "description": "", "branch": "late-j-2", "author": "alice",
             "state": "closed", "created": "2025-12-20T00:00:00Z",
             "merged_at": "2026-01-04T00:00:00Z", "closed_at": "2026-01-04T00:00:00Z"},
            {"source": "github", "repo": "o/r", "number": 4, "title": "Ghost J-9",
             "description": "", "branch": "ghost-j-9", "author": "alice",
             "state": "open", "created": "2026-01-06T00:00:00Z", "merged_at": None},
        ],
        "pr_comments": [],
    }
    jira = {
        "tickets": [
            {"source": "jira", "key": "J-1", "project": "J", "title": "J-1 title",
             "status": "Done", "status_category": "done", "type": "Story",
             "created": "2025-12-20T00:00:00Z", "updated": "2026-01-03T00:00:00Z",
             "closed": "2026-01-03T00:00:00Z"},
            {"source": "jira", "key": "J-2", "project": "J", "title": "J-2 title",
             "status": "Open", "status_category": "open", "type": "Story",
             "created": "2025-12-20T00:00:00Z", "updated": "2026-01-05T00:00:00Z",
             "closed": None},
            {"source": "jira", "key": "J-0", "project": "J", "title": "Dec only",
             "status": "Open", "status_category": "open", "type": "Story",
             "created": "2025-12-01T00:00:00Z", "updated": "2025-12-01T00:00:00Z",
             "closed": None},
        ],
        "ticket_comments": [
            {"source": "jira", "ticket_key": "J-1", "author": "a",
             "created": "2025-12-28T00:00:00Z", "body": "調査結果を共有します"},
            {"source": "jira", "ticket_key": "J-1", "author": "a",
             "created": "2026-01-02T00:00:00Z", "body": "実装しました"},
            {"source": "jira", "ticket_key": "J-0", "author": "a",
             "created": "2026-01-04T00:00:00Z", "body": "test"},
            {"source": "jira", "ticket_key": "J-2", "author": "a",
             "created": "2026-01-05T00:00:00Z", "body": "LGTM"},
        ],
    }
    backlog = {
        "tickets": [{
            "source": "backlog", "key": "B-1", "project": "B", "title": "Backlog item",
            "status": "Open", "status_category": "open", "type": "Task",
            "created": "2026-01-03T00:00:00Z", "updated": "2026-01-03T00:00:00Z",
            "closed": None,
        }],
        "ticket_comments": [{
            "source": "backlog", "ticket_key": "B-1", "author": "a",
            "created": "2026-01-03T01:00:00Z", "body": "",
        }],
    }
    rep = _report(
        tmp_path, month="2026-01", prev_months=1,
        months={"2025-12": ["J-0"], "2026-01": ["J-1", "J-2", "B-1"]},
        github=github, jira=jira, backlog=backlog,
    )
    wb = load_workbook(write_excel_report(rep, tmp_path / "reports"))

    ws3 = wb["3 Nhật ký comment"]
    assert _headers(ws3) == HEADERS_LOG
    assert _rows(ws3) == [
        ["B-1", "backlog", dt.datetime(2026, 1, 3, 1, 0), None],
        ["J-1", "jira", dt.datetime(2025, 12, 28, 0, 0), "調査結果を共有します"],
        ["J-1", "jira", dt.datetime(2026, 1, 2, 0, 0), "実装しました"],
        ["J-2", "jira", dt.datetime(2026, 1, 5, 0, 0), "LGTM"],
    ]
    assert ws3.tables["Table3CommentLog"].ref == "A1:D5"

    ws4 = wb["4 PR x Ticket"]
    assert _headers(ws4) == HEADERS_PR
    assert _rows(ws4) == [
        ["github", "o/r", 1, "Work J-1 J-2", "closed",
         dt.datetime(2026, 1, 2), dt.datetime(2026, 1, 3),
         "J-1", "J-1 title", "Done"],
        ["github", "o/r", 1, "Work J-1 J-2", "closed",
         dt.datetime(2026, 1, 2), dt.datetime(2026, 1, 3),
         "J-2", "J-2 title", "Open"],
        ["github", "o/r", 2, "Chore", "open",
         dt.datetime(2026, 1, 5), None, None, None, None],
        ["github", "o/r", 3, "Late J-2", "closed",
         dt.datetime(2025, 12, 20), dt.datetime(2026, 1, 4),
         "J-2", "J-2 title", "Open"],
        ["github", "o/r", 4, "Ghost J-9", "open",
         dt.datetime(2026, 1, 6), None, "J-9", None, None],
    ]
    assert ws4.tables["Table4PRTicket"].ref == "A1:J6"
```

- [ ] **Step 2: Chạy test để xác nhận fail**

Run: `python -m pytest tests/test_excel_report.py::test_sheet3_ticket_comment_log_and_sheet4_pr_pairs -v`
Expected: FAIL with `KeyError: '3 Nhật ký comment'`

- [ ] **Step 3: Implement Sheet 3 và Sheet 4 trong `metrics/excel_report.py`**

- Sheet 3 (`"3 Nhật ký comment"`, `"Table3CommentLog"`):
  - `ticket_comments` có `ticket_key` ∈ `report["month_keys"]`, mọi ngày (không lọc theo ngày comment); body rỗng → ô trống.
  - Cột: `ticket_key`, `source`, `created`, `body`; sắp theo `ticket_key` rồi `created` tăng dần.
- Sheet 4 (`"4 PR x Ticket"`, `"Table4PRTicket"`):
  - PR trong `frames["prs"]` có `created` hoặc `merged_at` trong khoảng tháng báo cáo `[start, end)` UTC.
  - Với mỗi PR: `ticket_keys` (list sorted unique từ `attach_ticket_keys`; rỗng/None/NaN coi như không có key):
    - Không key → 1 dòng với `Ticket key`, `Ticket tiêu đề`, `Ticket status` = `None`.
    - Có key → mỗi key 1 dòng, lặp các cột PR.
  - `Ticket tiêu đề`/`Ticket status` tra `frames["tickets"]` theo key; không có record → `None`.
  - `Trạng thái` = `prs.state`; `Merge lúc (UTC)` = `merged_at`.
  - Sắp theo `Nguồn`, `Repo`, `Số PR`, `Ticket key` (None xếp như chuỗi rỗng) tăng dần.

- [ ] **Step 4: Chạy test để xác nhận pass**

Run: `python -m pytest tests/test_excel_report.py -v`
Expected: PASS 5 test.

- [ ] **Step 5: Commit**

```bash
git add metrics/excel_report.py tests/test_excel_report.py
git commit -m "feat: add ticket comment log and PR-ticket sheets to Excel report"
```

---

### Task 6: Sheet 5 `5 Comment` và Sheet 6 `6 Phân loại comment`

**Files:**
- Modify: `metrics/excel_report.py`
- Test: `tests/test_excel_report.py`

**Interfaces:**
- Consumes: `report["frames"]` (`pr_comments`, `ticket_comments` với cột `label`, `phase`), `LABELS` từ `metrics.classify`, `PHASES`, `PHASE_UNKNOWN`.
- Produces:
  - Sheet `5 Comment`, Table `Table5Comments`, header: `Nguồn`, `Loại`, `Nơi`, `Ngày giờ (UTC)`, `Nhãn nội dung`, `Phase`, `Nội dung`.
  - Sheet `6 Phân loại comment`, Table `Table6CommentClass`, header: `Nhãn nội dung`, `investigation`, `estimation`, `design`, `implementation`, `test`, `release`, `unknown`, `Tổng`.
  - Workbook đủ 6 sheet đúng thứ tự.

- [ ] **Step 1: Viết test**

Thêm vào `tests/test_excel_report.py`:

```python
from metrics.classify import LABELS

HEADERS_COMMENT = [
    "Nguồn", "Loại", "Nơi", "Ngày giờ (UTC)", "Nhãn nội dung", "Phase", "Nội dung",
]
HEADERS_CROSSTAB = [
    "Nhãn nội dung", "investigation", "estimation", "design", "implementation",
    "test", "release", "unknown", "Tổng",
]
ALL_HEADERS = {
    "1 Ticket": HEADERS_TICKET,
    "2 Ticket theo tháng": HEADERS_ACTIVE,
    "3 Nhật ký comment": HEADERS_LOG,
    "4 PR x Ticket": HEADERS_PR,
    "5 Comment": HEADERS_COMMENT,
    "6 Phân loại comment": HEADERS_CROSSTAB,
}
SHEET_NAMES = list(ALL_HEADERS)


def test_sheet5_comments_and_sheet6_crosstab(tmp_path):
    github = {
        "prs": [{
            "source": "github", "repo": "o/r", "number": 1, "title": "J-1 work",
            "description": "", "branch": "j-1", "author": "alice", "state": "closed",
            "created": "2026-01-02T00:00:00Z", "merged_at": "2026-01-02T06:00:00Z",
        }],
        "pr_comments": [
            {"source": "github", "repo": "o/r", "pr_number": 1, "kind": "review_comment",
             "author": "bob", "created": "2026-01-02T02:00:00Z",
             "body": "must fix in design doc"},
            {"source": "github", "repo": "o/r", "pr_number": 1, "kind": "review_comment",
             "author": "bob", "created": "2026-01-02T03:00:00Z", "body": "LGTM"},
            {"source": "github", "repo": "o/r", "pr_number": 1, "kind": "review_summary",
             "author": "bob", "created": "2026-01-02T04:00:00Z", "body": ""},
            {"source": "github", "repo": "o/r", "pr_number": 1, "kind": "review_comment",
             "author": "bob", "created": "2025-12-31T23:00:00Z", "body": "bug test"},
        ],
    }
    tickets = [
        {"source": "jira", "key": "J-1", "project": "J", "title": "T1",
         "status": "Done", "status_category": "done", "type": "Story",
         "created": "2026-01-01T00:00:00Z", "updated": "2026-01-03T00:00:00Z",
         "closed": "2026-01-03T00:00:00Z"},
        {"source": "jira", "key": "J-2", "project": "J", "title": "T2",
         "status": "Open", "status_category": "open", "type": "Story",
         "created": "2026-01-01T00:00:00Z", "updated": "2026-01-01T00:00:00Z",
         "closed": None},
    ]
    comments = [
        ("J-1", "2026-01-04T00:00:00Z", "テストを実行しました"),
        ("J-1", "2026-01-05T00:00:00Z", "見積を更新しました"),
        ("J-1", "2026-01-05T01:00:00Z", "ありがとうございます"),
        ("J-1", "2026-01-07T00:00:00Z", "minor suggestion: design update"),
        ("J-2", "2026-01-06T00:00:00Z", "ready for release"),
        ("J-2", "2026-01-06T01:00:00Z", "調査結果を共有します"),
        ("J-2", "2026-01-06T02:00:00Z", "実装しました"),
    ]
    jira = {
        "tickets": tickets,
        "ticket_comments": [{
            "source": "jira", "ticket_key": key, "author": "a",
            "created": created, "body": body,
        } for key, created, body in comments],
    }
    rep = _report(tmp_path, months={"2026-01": ["J-1", "J-2"]}, github=github, jira=jira)
    wb = load_workbook(write_excel_report(rep, tmp_path / "reports"))
    assert wb.sheetnames == SHEET_NAMES

    ws5 = wb["5 Comment"]
    assert _headers(ws5) == HEADERS_COMMENT
    assert _rows(ws5) == [
        ["jira", "ticket_comment", "J-1", dt.datetime(2026, 1, 7),
         "minor", "design", "minor suggestion: design update"],
        ["jira", "ticket_comment", "J-2", dt.datetime(2026, 1, 6, 2),
         "unclassified", "implementation", "実装しました"],
        ["jira", "ticket_comment", "J-2", dt.datetime(2026, 1, 6, 1),
         "unclassified", "investigation", "調査結果を共有します"],
        ["jira", "ticket_comment", "J-2", dt.datetime(2026, 1, 6, 0),
         "unclassified", "release", "ready for release"],
        ["jira", "ticket_comment", "J-1", dt.datetime(2026, 1, 5, 1),
         "praise", "unknown", "ありがとうございます"],
        ["jira", "ticket_comment", "J-1", dt.datetime(2026, 1, 5, 0),
         "unclassified", "estimation", "見積を更新しました"],
        ["jira", "ticket_comment", "J-1", dt.datetime(2026, 1, 4, 0),
         "unclassified", "test", "テストを実行しました"],
        ["github", "review_comment", "o/r#1", dt.datetime(2026, 1, 2, 3),
         "praise", "unknown", "LGTM"],
        ["github", "review_comment", "o/r#1", dt.datetime(2026, 1, 2, 2),
         "blocker", "design", "must fix in design doc"],
    ]
    first_time = _rows(ws5)[0][3]
    assert isinstance(first_time, dt.datetime) and first_time.tzinfo is None
    assert ws5.tables["Table5Comments"].ref == "A1:G10"

    ws6 = wb["6 Phân loại comment"]
    assert _headers(ws6) == HEADERS_CROSSTAB
    assert _rows(ws6) == [
        ["blocker", 0, 0, 1, 0, 0, 0, 0, 1],
        ["major", 0, 0, 0, 0, 0, 0, 0, 0],
        ["minor", 0, 0, 1, 0, 0, 0, 0, 1],
        ["nit", 0, 0, 0, 0, 0, 0, 0, 0],
        ["question", 0, 0, 0, 0, 0, 0, 0, 0],
        ["praise", 0, 0, 0, 0, 0, 0, 2, 2],
        ["unclassified", 1, 1, 0, 1, 1, 1, 0, 5],
        ["Tổng", 1, 1, 2, 1, 1, 1, 2, 9],
    ]
    assert ws6.tables["Table6CommentClass"].ref == "A1:I9"


def test_workbook_sheets_empty_report_and_no_people_columns(tmp_path):
    rep = _report(tmp_path, months={"2026-01": []})
    wb = load_workbook(write_excel_report(rep, tmp_path / "reports"))
    assert wb.sheetnames == SHEET_NAMES
    for name in SHEET_NAMES[:5]:
        ws = wb[name]
        assert _headers(ws) == ALL_HEADERS[name]
        assert ws.max_row == 1
        assert len(ws.tables) == 0
    ws6 = wb["6 Phân loại comment"]
    assert _headers(ws6) == HEADERS_CROSSTAB
    assert _rows(ws6) == [[label] + [0] * 8 for label in LABELS] + [["Tổng"] + [0] * 8]
    assert len(ws6.tables) == 0
    for name in SHEET_NAMES:
        for header in ALL_HEADERS[name]:
            low = header.lower()
            assert not any(word in low for word in ("author", "tác giả", "assignee", "reporter"))


def test_untrusted_text_control_chars_and_cell_limits(tmp_path):
    long_body = "x" * 40000
    bodies = [
        "+1 please", "-1 please", "@sum please", "=1+1 check",
        "<script>alert(1)</script>", "bad\x00char", long_body,
    ]
    jira = {
        "tickets": [{
            "source": "jira", "key": "J-1", "project": "J", "title": "=cmd()",
            "status": "Open", "status_category": "open", "type": "Story",
            "created": "2026-01-01T00:00:00Z", "updated": "2026-01-01T00:00:00Z",
            "closed": None,
        }],
        "ticket_comments": [{
            "source": "jira", "ticket_key": "J-1", "author": "a",
            "created": f"2026-01-02T0{i}:00:00Z", "body": body,
        } for i, body in enumerate(bodies)],
    }
    rep = _report(tmp_path, months={"2026-01": ["J-1"]}, jira=jira)
    wb = load_workbook(write_excel_report(rep, tmp_path / "reports"))

    title_cell = wb["1 Ticket"].cell(row=2, column=4)
    assert title_cell.value == "=cmd()"
    assert title_cell.data_type == "s"

    ws5 = wb["5 Comment"]
    cells = [ws5.cell(row=r, column=7) for r in range(2, ws5.max_row + 1)]
    by_val = {c.value: c for c in cells}
    for prefix in ("+1 please", "-1 please", "@sum please", "=1+1 check"):
        assert by_val[prefix].data_type == "s"
    assert "<script>alert(1)</script>" in by_val
    assert "badchar" in by_val
    assert "x" * 32767 in by_val
    assert all(c.data_type != "f" for ws in wb.worksheets for row in ws.iter_rows() for c in row)
```

- [ ] **Step 2: Chạy test để xác nhận fail**

Run: `python -m pytest tests/test_excel_report.py::test_sheet5_comments_and_sheet6_crosstab -v`
Expected: FAIL with `KeyError: '5 Comment'`

- [ ] **Step 3: Implement Sheet 5 và Sheet 6 trong `metrics/excel_report.py`**

- Tập comment dùng chung cho Sheet 5 & 6:
  - Gộp `frames["pr_comments"]` và `frames["ticket_comments"]` có `created` trong khoảng tháng báo cáo `[start, end)` UTC và `label.notna()`.
  - PR comment: `Nguồn` = `source`; `Loại` = `kind`; `Nơi` = `f"{repo}#{pr_number int}"`; `Ngày giờ` = `created`; `Nhãn nội dung` = `label`; `Phase` = `phase`; `Nội dung` = `body`.
  - Ticket comment: `Nguồn` = `source`; `Loại` = `"ticket_comment"`; `Nơi` = `ticket_key`.
  - Sắp theo `Ngày giờ (UTC)` giảm dần, tie-break `Nguồn`, `Nơi`, `Loại` tăng dần.
- Sheet 6: đếm từ đúng tập trên; hàng = `LABELS`, cột = `PHASES` + `PHASE_UNKNOWN`, thêm `Tổng` cột/hàng; header đúng `HEADERS_CROSSTAB`; ghi int (0 khi không có).
- `write_excel_report` tạo đủ 6 sheet theo đúng thứ tự (`1 Ticket`, `2 Ticket theo tháng`, `3 Nhật ký comment`, `4 PR x Ticket`, `5 Comment`, `6 Phân loại comment`).

- [ ] **Step 4: Chạy test để xác nhận pass**

Run: `python -m pytest tests/test_excel_report.py -v`
Expected: PASS 8 test.

- [ ] **Step 5: Commit**

```bash
git add metrics/excel_report.py tests/test_excel_report.py
git commit -m "feat: add comment list and phase crosstab sheets to Excel report"
```

---

### Task 7: Nối CLI, demo data và docs

**Files:**
- Modify: `report.py`
- Modify: `make_demo_data.py`
- Modify: `README.md`
- Modify: `CLAUDE.md`
- Test: `tests/test_report_cli.py`, `tests/test_demo_data.py`

**Interfaces:**
- Consumes: `write_excel_report` từ Task 3; `COMMENT_POOL` trong `make_demo_data.py`.
- Produces: CLI in thêm `Excel: <path>`; demo data có comment đủ phase (kể cả `unknown`); tài liệu cập nhật.

- [ ] **Step 1: Viết test**

Sửa `tests/test_report_cli.py` — thêm import `load_workbook` và cập nhật test:

```python
def test_report_cli_writes_csv_html_and_excel(tmp_path):
    env = os.environ | {
        "DATA_DIR": str(ROOT / "tests/fixtures/raw"),
        "TEAMS_PATH": str(ROOT / "tests/fixtures/teams.yml"),
        "TEAMS_DIR": str(ROOT / "tests/fixtures/teams"),
        "PROCESSED_DIR": str(tmp_path / "processed"),
        "REPORTS_DIR": str(tmp_path / "reports"),
    }
    r = subprocess.run(
        [sys.executable, str(ROOT / "report.py"), "--team", "team-a", "--month", "2026-01"],
        env=env, capture_output=True, text=True, encoding="utf-8",
    )
    assert r.returncode == 0, r.stderr
    processed = tmp_path / "processed"
    for name in ("tickets.csv", "prs.csv", "pr_comments_classified.csv",
                 "ticket_comments_classified.csv"):
        assert (processed / name).exists()
    report_html = tmp_path / "reports" / "team-a-2026-01.html"
    assert report_html.exists()
    text = report_html.read_text(encoding="utf-8")
    assert "<svg" in text and "team-a" in text
    assert "team-a" in r.stdout and str(report_html) in r.stdout
    report_xlsx = tmp_path / "reports" / "team-a-2026-01.xlsx"
    assert report_xlsx.exists()
    assert str(report_xlsx) in r.stdout
    assert len(load_workbook(report_xlsx).sheetnames) == 6
```

Sửa `tests/test_demo_data.py` — import thêm `load_workbook` và `write_excel_report`, thêm vào vòng lặp:

```python
from openpyxl import load_workbook
...
    seen_phases = set()
    for team in info["teams"]:
        for ym in info["months"]:
            rep = build_team_report(...)
            for key in ("pr_comments", "ticket_comments"):
                seen_phases |= set(rep["frames"][key]["phase"].dropna())
            ...
            excel_path = write_excel_report(rep, tmp_path / "reports" / team)
            assert excel_path.exists()
            assert len(load_workbook(excel_path).sheetnames) == 6
    assert "unknown" in seen_phases
    assert len(seen_phases - {"unknown"}) >= 2
```

- [ ] **Step 2: Chạy test để xác nhận fail**

Run: `python -m pytest tests/test_report_cli.py tests/test_demo_data.py -v`
Expected: FAIL (stdout thiếu `Excel:` / chưa có hàm `write_excel_report` trong CLI; demo chưa có phase đủ).

- [ ] **Step 3: Implement**

- `report.py`:
  - Thêm `from metrics.excel_report import write_excel_report`.
  - Sau `html_path = write_html_report(...)`: `excel_path = write_excel_report(report, args.reports_dir)`.
  - In thêm `print(f"Excel: {excel_path}")` sau dòng HTML.
  - Cập nhật description argparse: `"Build team report: processed CSVs + self-contained HTML + Excel"`.
- `make_demo_data.py`: thêm vào `COMMENT_POOL`:
  `"調査結果を共有します"`, `"見積を更新しました"`, `"Design doc is ready"`, `"実装しました"`, `"test passed"`, `"ready for release"`, `"minor: update the design doc"`.
  (Nếu test coverage `seen_labels == set(LABELS)` hoặc phase assertion fail do seed, điều chỉnh pool để vẫn phủ đủ 7 nhãn và ≥2 phase khác `unknown` + `unknown` — giữ nguyên bản chất test, không nới assertion.)
- `README.md`:
  - Mô tả output có Excel; bỏ câu "Muốn báo cáo Excel cho manager thì tạo riêng từ `data/processed/*.csv`".
  - Thêm đoạn mô tả `reports/<team>-<YYYY-MM>.xlsx` 6 sheet (`1 Ticket`, `2 Ticket theo tháng`, `3 Nhật ký comment`, `4 PR x Ticket`, `5 Comment`, `6 Phân loại comment`), mỗi sheet một Excel Table, không cột tác giả/assignee/reporter, giờ UTC.
  - Mục "Cách đọc số liệu": thêm bullet phase comment (`PHASES`/`PHASE_KEYWORDS` trong `metrics/classify.py`, ưu tiên theo thứ tự phase, không khớp → `unknown`, Sheet 6 là bảng chéo nhãn × phase).
  - Mục "Cấu trúc": thêm `metrics/excel_report.py`; mục Design thêm link spec mới.
- `CLAUDE.md`:
  - Architecture step 2: `report.py` import thêm `write_excel_report`; mô tả file xlsx sinh cạnh HTML/CSV.
  - Data flow: `filter_comments` gắn `label` + `phase`; `build_team_report` trả thêm `month_keys_by_month`, `links`.
  - Key rules: thêm phase classification (bảng keyword, first-match, `unknown`), Excel report (6 sheet, Excel Table, formula-safe, naive UTC, không cột người, `openpyxl`).
  - Tests: thêm `tests/test_excel_report.py`.

- [ ] **Step 4: Chạy test để xác nhận pass + full suite**

Run: `python -m pytest tests/test_report_cli.py tests/test_demo_data.py -v`
Expected: PASS
Run: `python -m pytest -q`
Expected: toàn bộ test PASS.

- [ ] **Step 5: Commit**

```bash
git add report.py make_demo_data.py README.md CLAUDE.md tests/test_report_cli.py tests/test_demo_data.py
git commit -m "feat: wire Excel report into CLI, demo data and docs"
```

---

## Self-check sau khi viết

- Spec coverage: phase classification (Task 1), report fields (Task 2), 6 sheets (Task 3–6), CLI/demo/docs (Task 7), tests cho formula safety/control chars/empty/missing (Task 3, 5, 6).
- Kiểu dữ liệu: `write_excel_report(report, out_dir="reports", filename=None) -> Path`; header/sheet/table name khớp nhau giữa các task; `phase`/`month_keys_by_month`/`links` có từ Task 1–2 trước khi Excel dùng.
