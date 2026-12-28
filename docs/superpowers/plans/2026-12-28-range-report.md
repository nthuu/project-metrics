# Report theo kỳ tháng Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Báo cáo theo kỳ tháng chọn được (`--from-month`/`--to-month`), mặc định toàn bộ data, một file cho cả kỳ; giữ nguyên báo cáo 1 tháng (`--month`) và chế độ gọi cũ.

**Architecture:** `build_team_report(team, from_month, to_month=None)` có 2 chế độ: `to_month is None` = single-month legacy (trend `months_window`, retro so tháng trước); `to_month` có = range mode (scope = các tháng trong kỳ, trend = các tháng trong kỳ, `current` tổng hợp trên biên kỳ, retro không so sánh). CLI chọn kỳ mặc định từ `config.available_months` (quét `tickets-YYYY-MM.csv`). HTML/Excel đọc `from_month`/`to_month`/`month_keys`/`trend` từ report.

**Tech Stack:** Python 3.12+, pandas, openpyxl, pytest.

**Spec:** `docs/superpowers/specs/2026-12-28-range-report-design.md`

## Global Constraints

- Chế độ 1 tháng (gọi `build_team_report(team, month)` hoặc CLI `--month`) giữ nguyên: trend `prev_months + 1` tháng, retro so tháng trước, tên file `reports/<team>-<month>.html/.xlsx`.
- Chế độ kỳ: `current` tổng hợp trên `[đầu from_month, đầu tháng sau to_month)` UTC; ticket scope = hợp key các tháng trong kỳ (dedupe); trend = các tháng trong kỳ; retro chỉ rule tuyệt đối (không dòng so sánh).
- Report dict: thêm `from_month`, `to_month`, `months`; bỏ `month`. `month_keys` = scope kỳ; `month_keys_by_month` = trend months.
- Không cờ CLI = toàn bộ data: `available_months` từ `teams/<team>/tickets-YYYY-MM.csv`; không có file nào → tháng hiện tại. Chỉ `--from-month` → to = tháng cuối có sẵn; chỉ `--to-month` → from = tháng đầu có sẵn.
- `--month` không dùng chung với `--from-month`/`--to-month`; format `YYYY-MM` sai hoặc from > to → lỗi (CLI exit non-zero; `build_team_report` raise `ValueError`).
- Tên file: from == to → `<team>-<from>.<ext>`; từ != to → `<team>-<from>_<to>.<ext>`.
- Chữ "kỳ"/"period" trong HTML/retro dùng chung cho cả 2 chế độ; header/title vẫn "Tháng/Month" khi from == to, "Kỳ/Period from – to" khi từ != to.
- Không đổi fetch/raw schema, công thức metric, nhãn/phase keyword, sheet/thứ tự Excel, contract an toàn Excel.
- Chạy test: trên checkout macOS hiện tại `.venv` là venv Windows, dùng `uv run --no-project --python 3.13 --with pytest --with pandas --with pyyaml --with python-dotenv --with requests --with openpyxl python -m pytest ...`; trên máy Windows dùng `.venv/Scripts/python -m pytest ...`. Các lệnh dưới viết `python -m pytest` — thay `python` bằng lệnh tương ứng.

## Review Focus

1. Hồi quy báo cáo 1 tháng: `build_team_report(team, M)` và CLI `--month M` vẫn ra `reports/<team>-<M>.*`, trend `prev_months+1` tháng, retro so tháng trước — Task 2, 3, 4, 5.
2. Biên kỳ: sự kiện ngày đầu `from_month` được tính, ngày đầu tháng sau `to_month` bị loại; ticket scope là hợp danh sách các tháng trong kỳ (dedupe), không lọt ticket/list ngoài kỳ — Task 2, 5.
3. Chế độ kỳ không có kết luận "so với tháng trước"; dòng tuyệt đối đổi sang "trong kỳ" và `RETRO_EN` khớp — Task 2, 4.
4. HTML kỳ hiển thị đúng nhãn `Kỳ from – to` / `Period`, data attributes/JS title không còn dùng `data-month`, bảng chi tiết gồm cả kỳ và loại dữ liệu ngoài kỳ — Task 4.
5. CLI mặc định/cờ lẻ: không cờ = dải CSV min..max; chỉ `--from-month`/`--to-month` lấy biên còn lại từ CSV; kết hợp `--month` hoặc from > to hoặc format sai → exit khác 0 — Task 3.

---

### Task 0: Commit design doc và plan

**Files:**
- Add: `docs/superpowers/specs/2026-12-28-range-report-design.md`
- Add: `docs/superpowers/plans/2026-12-28-range-report.md`

- [ ] **Step 1: Commit hai tài liệu**

```bash
git add docs/superpowers/specs/2026-12-28-range-report-design.md docs/superpowers/plans/2026-12-28-range-report.md
git commit -m "docs: add month-range report design and implementation plan"
```

---

### Task 1: `config.available_months`

**Files:**
- Modify: `metrics/config.py`
- Test: `tests/test_config.py`

**Interfaces:**
- Produces: `available_months(team: str, teams_dir="teams") -> list[str]` — các tháng `YYYY-MM` lấy từ tên file `tickets-YYYY-MM.csv` trong `teams_dir/<team>/`, sorted; thư mục thiếu → `[]`.

- [ ] **Step 1: Viết test**

Thêm vào `tests/test_config.py`:

```python
def test_available_months_scans_ticket_csv_files(tmp_path):
    from metrics.config import available_months

    tdir = tmp_path / "teams" / "t"
    tdir.mkdir(parents=True)
    (tdir / "tickets-2026-02.csv").write_text("key\n", encoding="utf-8")
    (tdir / "tickets-2026-01.csv").write_text("key\n", encoding="utf-8")
    (tdir / "notes.txt").write_text("x", encoding="utf-8")
    (tdir / "tickets-2026-1.csv").write_text("key\n", encoding="utf-8")
    assert available_months("t", tmp_path / "teams") == ["2026-01", "2026-02"]


def test_available_months_missing_team_returns_empty(tmp_path):
    from metrics.config import available_months

    assert available_months("nope", tmp_path / "teams") == []
```

- [ ] **Step 2: Chạy test để xác nhận fail**

Run: `python -m pytest tests/test_config.py::test_available_months_scans_ticket_csv_files -v`
Expected: FAIL with `ImportError: cannot import name 'available_months'`

- [ ] **Step 3: Implement trong `metrics/config.py`**

- Thêm `import re`; hằng `_TICKET_MONTH_RE = re.compile(r"^tickets-(\d{4}-\d{2})\.csv$")`.
- `available_months(team: str, teams_dir="teams") -> list[str]`: thư mục `Path(teams_dir) / team`; nếu không phải dir → `[]`; duyệt `iterdir()`, file khớp regex → thêm group(1); trả `sorted(...)`.

- [ ] **Step 4: Chạy test để xác nhận pass**

Run: `python -m pytest tests/test_config.py -q`
Expected: PASS toàn bộ file.

- [ ] **Step 5: Commit**

```bash
git add metrics/config.py tests/test_config.py
git commit -m "feat: add available_months helper for team ticket CSVs"
```

---

### Task 2: `build_team_report` chế độ kỳ (range mode)

**Files:**
- Modify: `metrics/report.py`
- Test: `tests/test_report.py`

**Interfaces:**
- Consumes: `config.months_window`, `config.previous_month`, `config.ticket_keys_by_month`, helpers hiện có (`_pr_metrics`, `_comment_metrics`, `_ticket_metrics`, `_retro_points`, `_examples`, `_repeated_comments`).
- Produces:
  - `build_team_report(team: str, from_month: str, to_month: str | None = None, data_dir="data/raw", teams_path="teams.yml", teams_dir="teams", prev_months: int = 5) -> dict`
  - Range mode khi `to_month is not None` (kể cả from == to): `months = months_between(from,to)`, `month_keys` = hợp key các tháng kỳ, `current` tổng hợp biên kỳ, `trend` các tháng kỳ, `retro` `prev=None`.
  - Single-month mode khi `to_month is None`: giữ nguyên hành vi cũ (trend `months_window`, scope tháng, retro so tháng trước).
  - Report dict có `from_month`, `to_month`, `months`; bỏ `month`. `month_keys_by_month` = trend months.
  - `ValueError` nếu format tháng sai hoặc `from_month > to_month`.
  - `_retro_points` dòng tuyệt đối đổi thành `Tỷ lệ hoàn thành ticket trong kỳ dưới 80%.`

- [ ] **Step 1: Viết test**

Sửa `_report` trong `tests/test_report.py` (thêm `to_month`, import `pytest` ở đầu file) và thêm test:

```python
def _report(tmp_path, month="2026-01", prev_months=5, to_month=None, **setup_kw):
    paths = _setup(tmp_path, **setup_kw)
    return build_team_report("t", month, to_month, **paths, prev_months=prev_months)


def test_report_single_month_exposes_period_fields(tmp_path):
    rep = _report(tmp_path, month="2026-01", prev_months=1, months={"2026-01": []})
    assert rep["from_month"] == "2026-01"
    assert rep["to_month"] == "2026-01"
    assert rep["months"] == ["2025-12", "2026-01"]
    assert "month" not in rep


def test_report_range_rejects_bad_bounds(tmp_path):
    import pytest

    with pytest.raises(ValueError):
        _report(tmp_path / "bad", month="2026-13", months={"2026-01": []})
    with pytest.raises(ValueError):
        _report(tmp_path / "bad2", month="2026-01", to_month="2026-1", months={"2026-01": []})
    with pytest.raises(ValueError):
        _report(tmp_path / "order", month="2026-03", to_month="2026-01", months={"2026-01": []})


def test_report_range_mode_aggregates_across_months(tmp_path):
    github = {
        "prs": [
            {"source": "github", "repo": "o/r", "number": 1, "title": "J-1 fix",
             "branch": "j-1", "author": "alice", "state": "closed",
             "created": "2025-12-05T00:00:00Z", "merged_at": "2025-12-06T00:00:00Z"},
            {"source": "github", "repo": "o/r", "number": 2, "title": "J-2 fix",
             "branch": "j-2", "author": "alice", "state": "closed",
             "created": "2026-01-02T00:00:00Z", "merged_at": "2026-01-02T12:00:00Z"},
            {"source": "github", "repo": "o/r", "number": 3, "title": "chore",
             "branch": "chore", "author": "alice", "state": "open",
             "created": "2026-01-10T00:00:00Z", "merged_at": None},
        ],
        "pr_comments": [
            {"source": "github", "repo": "o/r", "pr_number": 1, "kind": "review_comment",
             "author": "bob", "created": "2025-12-05T10:00:00Z", "body": "LGTM"},
            {"source": "github", "repo": "o/r", "pr_number": 2, "kind": "review_comment",
             "author": "bob", "created": "2026-01-02T02:00:00Z", "body": "must fix"},
        ],
    }
    jira = {
        "tickets": [
            {"source": "jira", "key": "J-1", "project": "J", "title": "Dec done",
             "status": "Done", "status_category": "done", "type": "Story",
             "created": "2025-12-10T00:00:00Z", "updated": "2025-12-20T00:00:00Z",
             "closed": "2025-12-20T00:00:00Z"},
            {"source": "jira", "key": "J-2", "project": "J", "title": "Jan done",
             "status": "Done", "status_category": "done", "type": "Story",
             "created": "2026-01-02T00:00:00Z", "updated": "2026-01-03T00:00:00Z",
             "closed": "2026-01-03T00:00:00Z"},
            {"source": "jira", "key": "J-3", "project": "J", "title": "Jan open",
             "status": "Open", "status_category": "open", "type": "Bug",
             "created": "2026-01-05T00:00:00Z", "updated": "2026-01-05T00:00:00Z",
             "closed": None},
            {"source": "jira", "key": "J-4", "project": "J", "title": "Outside list",
             "status": "Open", "status_category": "open", "type": "Story",
             "created": "2026-01-06T00:00:00Z", "updated": "2026-01-06T00:00:00Z",
             "closed": None},
        ],
        "ticket_comments": [
            {"source": "jira", "ticket_key": "J-1", "author": "a",
             "created": "2025-12-15T00:00:00Z", "body": "minor"},
            {"source": "jira", "ticket_key": "J-2", "author": "a",
             "created": "2026-01-02T01:00:00Z", "body": "bug"},
        ],
    }
    rep = _report(
        tmp_path, month="2025-12", to_month="2026-01",
        months={"2025-12": ["J-1"], "2026-01": ["J-2", "J-3"]},
        github=github, jira=jira,
    )
    assert rep["from_month"] == "2025-12" and rep["to_month"] == "2026-01"
    assert rep["months"] == ["2025-12", "2026-01"]
    assert "month" not in rep
    assert rep["month_keys_by_month"] == {
        "2025-12": {"J-1"}, "2026-01": {"J-2", "J-3"},
    }
    assert rep["month_keys"] == {"J-1", "J-2", "J-3"}
    assert [t["month"] for t in rep["trend"]] == ["2025-12", "2026-01"]
    assert rep["trend"][0]["tickets"]["completion_rate"] == 1.0
    assert rep["trend"][1]["tickets"]["completion_rate"] == 0.5

    pr, com, tic = rep["current"]["pr"], rep["current"]["comments"], rep["current"]["tickets"]
    assert pr["opened"] == 3 and pr["merged"] == 2
    assert pr["median_merge_hours"] == 18.0
    assert com["total"] == 4
    assert com["counts"]["blocker"] == 1 and com["counts"]["major"] == 1
    assert tic["in_list"] == 3 and tic["closed_in_month"] == 2
    assert tic["completion_rate"] == 0.6667
    assert tic["median_lead_days"] == 5.5
    assert tic["tickets_with_blocker_ratio"] == 0.3333
    assert tic["median_prs_per_ticket"] == 1.0
    assert rep["examples"]["blocker"] == ["must fix"]
    assert rep["examples"]["praise"] == ["LGTM"]
    assert rep["retro"] == ["Tỷ lệ hoàn thành ticket trong kỳ dưới 80%."]
```

- [ ] **Step 2: Chạy test để xác nhận fail**

Run: `python -m pytest tests/test_report.py::test_report_range_mode_aggregates_across_months -v`
Expected: FAIL (report không có `from_month` / TypeError do chữ ký cũ không nhận `to_month`)

- [ ] **Step 3: Implement trong `metrics/report.py`**

- Thêm `import re`; hằng `_MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")`; helper `_check_month(value) -> None` raise `ValueError` nếu sai; helper `_range_months(from_month, to_month) -> list[str]` dùng `pd.date_range(f"{from_month}-01", f"{to_month}-01", freq="MS")` trả `p.strftime("%Y-%m")`.
- Đổi chữ ký `build_team_report(team, from_month, to_month=None, data_dir="data/raw", teams_path="teams.yml", teams_dir="teams", prev_months=5)`.
- Đầu hàm: `_check_month(from_month)`; nếu `to_month is not None`: `_check_month(to_month)`; nếu `to_month < from_month`: raise `ValueError`.
- `single = to_month is None`:
  - `months = months_window(from_month, prev_months + 1) if single else _range_months(from_month, to_month)`
  - `scope_months = [from_month] if single else months`
  - `scope_keys = set().union(*(month_keys.get(ym, set()) for ym in scope_months)) if scope_months else set()`
  - `all_month_keys = set().union(*month_keys.values()) if month_keys else set()` (như cũ)
- Giữ nguyên phần scope frames, links, difficulty, `metrics_for(ym)`.
- `trend = [{"month": ym, **metrics_for(ym)} for ym in months]`.
- `current`:
  - single: `metrics_for(from_month)`.
  - range: `start, _ = _month_bounds(from_month)`; `_, end = _month_bounds(to_month)`; `period_tickets = tickets[tickets["key"].isin(scope_keys)]`; dict với `pr: _pr_metrics(prs, pr_comments, start, end, size)`, `comments: _comment_metrics(pr_comments, ticket_comments, start, end)`, `tickets: _ticket_metrics(period_tickets, ticket_comments, links, prs, len(scope_keys), start, end, OPEN_LONG_DAYS, size)`.
- `prev`: single → `previous_month(from_month)` nếu có trong `months` thì `metrics_for(prev_ym)`; range → `None`.
- `s = _month_bounds(from_month)[0]`; `e = _month_bounds(to_month or from_month)[1]`; dùng cho `_examples`, `_repeated_comments`.
- Return dict: bỏ `"month"`, thêm `"from_month": from_month`, `"to_month": to_month or from_month`, `"months": months`; `"month_keys": scope_keys`; `"month_keys_by_month": {ym: set(keys) ...}`; `"links": links`; các key còn lại giữ nguyên.
- `_retro_points`: đổi dòng đầu thành `"Tỷ lệ hoàn thành ticket trong kỳ dưới 80%."` (giữ nguyên 3 dòng còn lại).

- [ ] **Step 4: Chạy test để xác nhận pass**

Run: `python -m pytest tests/test_report.py -q`
Expected: PASS toàn bộ file (gồm các test 1 tháng cũ).

- [ ] **Step 5: Commit**

```bash
git add metrics/report.py tests/test_report.py
git commit -m "feat: support month-range period in build_team_report"
```

---

### Task 3: CLI `report.py` — cờ kỳ, mặc định toàn bộ data, validation

**Files:**
- Modify: `report.py`
- Test: `tests/test_report_cli.py`

**Interfaces:**
- Consumes: `metrics.report.build_team_report(team, from_month, to_month)`; `metrics.config.available_months(team, teams_dir)`.
- Produces: CLI flags `--from-month`/`--to-month` (env `FROM_MONTH`/`TO_MONTH`), giữ `--month` (env `MONTH`); không cờ = dải tháng CSV; summary line `Tháng: M` hoặc `Kỳ: from – to`.

- [ ] **Step 1: Viết test**

Thêm vào `tests/test_report_cli.py`:

```python
def test_report_cli_range_and_default_period(tmp_path):
    import shutil

    teams_dir = tmp_path / "teams"
    shutil.copytree(ROOT / "tests/fixtures/teams", teams_dir)
    (teams_dir / "team-a" / "tickets-2026-02.csv").write_text("key\nJ-2\n", encoding="utf-8")
    base_env = os.environ | {
        "DATA_DIR": str(ROOT / "tests/fixtures/raw"),
        "TEAMS_PATH": str(ROOT / "tests/fixtures/teams.yml"),
        "TEAMS_DIR": str(teams_dir),
        "PROCESSED_DIR": str(tmp_path / "processed"),
    }

    def run(reports_name, *args):
        env = base_env | {"REPORTS_DIR": str(tmp_path / reports_name)}
        return subprocess.run(
            [sys.executable, str(ROOT / "report.py"), "--team", "team-a", *args],
            env=env, capture_output=True, text=True, encoding="utf-8",
        )

    r = run("reports_range", "--from-month", "2026-01", "--to-month", "2026-02")
    assert r.returncode == 0, r.stderr
    assert "Kỳ: 2026-01 – 2026-02" in r.stdout
    for ext in ("html", "xlsx"):
        assert (tmp_path / "reports_range" / f"team-a-2026-01_2026-02.{ext}").exists()

    r = run("reports_default")
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "reports_default" / "team-a-2026-01_2026-02.html").exists()
    assert (tmp_path / "reports_default" / "team-a-2026-01_2026-02.xlsx").exists()

    r = run("reports_from", "--from-month", "2026-02")
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "reports_from" / "team-a-2026-02.html").exists()
    assert (tmp_path / "reports_from" / "team-a-2026-02.xlsx").exists()

    r = run("reports_to", "--to-month", "2026-01")
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "reports_to" / "team-a-2026-01.html").exists()
    assert (tmp_path / "reports_to" / "team-a-2026-01.xlsx").exists()


def test_report_cli_rejects_bad_period_flags(tmp_path):
    env = os.environ | {
        "DATA_DIR": str(ROOT / "tests/fixtures/raw"),
        "TEAMS_PATH": str(ROOT / "tests/fixtures/teams.yml"),
        "TEAMS_DIR": str(ROOT / "tests/fixtures/teams"),
        "PROCESSED_DIR": str(tmp_path / "processed"),
        "REPORTS_DIR": str(tmp_path / "reports"),
    }
    cases = [
        ["--month", "2026-01", "--from-month", "2026-01"],
        ["--from-month", "2026-03", "--to-month", "2026-01"],
        ["--from-month", "2026-13"],
    ]
    for args in cases:
        r = subprocess.run(
            [sys.executable, str(ROOT / "report.py"), "--team", "team-a", *args],
            env=env, capture_output=True, text=True, encoding="utf-8",
        )
        assert r.returncode != 0, args
```

- [ ] **Step 2: Chạy test để xác nhận fail**

Run: `python -m pytest tests/test_report_cli.py::test_report_cli_range_and_default_period -v`
Expected: FAIL (CLI chưa có `--from-month`, argparse báo unrecognized arguments)

- [ ] **Step 3: Implement trong `report.py`**

- Import `available_months` từ `metrics.config`.
- `--month` default đổi thành `os.getenv("MONTH") or None`; thêm:
  ```python
  parser.add_argument("--from-month", default=os.getenv("FROM_MONTH") or None)
  parser.add_argument("--to-month", default=os.getenv("TO_MONTH") or None)
  ```
- Nếu `args.month` và (`args.from_month` hoặc `args.to_month`): `parser.error("--month cannot be combined with --from-month/--to-month")`.
- Chọn kỳ:
  - `args.month` → `from_month, to_month = args.month, None` (single-month mode).
  - Ngược lại: `months = available_months(team, args.teams_dir)`; `fallback = dt.date.today().strftime("%Y-%m")`; `from_month = args.from_month or (months[0] if months else fallback)`; `to_month = args.to_month or (months[-1] if months else from_month)`.
- Gọi `build_team_report(team, from_month, to_month, data_dir=..., teams_path=..., teams_dir=...)` trong `try/except ValueError` → `parser.error(str(exc))`.
- In summary: `Tháng: {from_month}` nếu `from_month == to_month`, ngược lại `Kỳ: {from_month} – {to_month}`; giữ các dòng CSV/HTML/Excel như cũ.

- [ ] **Step 4: Chạy test để xác nhận pass**

Run: `python -m pytest tests/test_report_cli.py -q`
Expected: PASS toàn bộ file.

- [ ] **Step 5: Commit**

```bash
git add report.py tests/test_report_cli.py
git commit -m "feat: add month-range CLI flags and all-data default"
```

---

### Task 4: HTML report theo kỳ + wording "kỳ"

**Files:**
- Modify: `metrics/html_report.py`
- Test: `tests/test_html_report.py`

**Interfaces:**
- Consumes: `report["from_month"]`, `report["to_month"]`, `report["month_keys"]`, `report["trend"]` từ Task 2.
- Produces: period label VI/EN; `<html>` attrs `data-from-month`, `data-to-month`, `data-period-vi`, `data-period-en` (bỏ `data-month`); title JS theo ngôn ngữ; bảng chi tiết PR theo biên kỳ; nhãn "kỳ"/"period"; file mặc định `<team>-<from>_<to>.html` (from == to → `<team>-<from>.html`).

- [ ] **Step 1: Viết test**

Thêm vào `tests/test_html_report.py`:

```python
def test_html_range_report_shows_period_and_scope(tmp_path):
    github = {
        "prs": [
            {"source": "github", "repo": "o/r", "number": 1, "title": "J-1 JanPR",
             "branch": "j-1", "author": "alice", "state": "closed",
             "created": "2026-01-05T00:00:00Z", "merged_at": "2026-01-06T00:00:00Z"},
            {"source": "github", "repo": "o/r", "number": 2, "title": "J-2 FebPR",
             "branch": "j-2", "author": "alice", "state": "closed",
             "created": "2026-02-05T00:00:00Z", "merged_at": "2026-02-06T00:00:00Z"},
            {"source": "github", "repo": "o/r", "number": 3, "title": "J-3 MarPR",
             "branch": "j-3", "author": "alice", "state": "closed",
             "created": "2026-03-05T00:00:00Z", "merged_at": "2026-03-06T00:00:00Z"},
        ],
        "pr_comments": [],
    }
    jira = {"tickets": [
        {"source": "jira", "key": "J-1", "project": "J", "title": "T1",
         "status": "Done", "status_category": "done", "type": "Story",
         "created": "2026-01-01T00:00:00Z", "updated": "2026-01-02T00:00:00Z",
         "closed": "2026-01-02T00:00:00Z"},
        {"source": "jira", "key": "J-2", "project": "J", "title": "T2",
         "status": "Done", "status_category": "done", "type": "Story",
         "created": "2026-02-01T00:00:00Z", "updated": "2026-02-02T00:00:00Z",
         "closed": "2026-02-02T00:00:00Z"},
        {"source": "jira", "key": "J-3", "project": "J", "title": "T3",
         "status": "Done", "status_category": "done", "type": "Story",
         "created": "2026-03-01T00:00:00Z", "updated": "2026-03-02T00:00:00Z",
         "closed": "2026-03-02T00:00:00Z"},
    ], "ticket_comments": []}
    rep = _report(
        tmp_path, month="2026-01", to_month="2026-02",
        months={"2026-01": ["J-1"], "2026-02": ["J-2"], "2026-03": ["J-3"]},
        github=github, jira=jira,
    )
    path = write_html_report(rep, tmp_path / "reports")
    assert path == tmp_path / "reports" / "t-2026-01_2026-02.html"
    html = path.read_text(encoding="utf-8")
    assert "Kỳ 2026-01 – 2026-02" in html
    assert 'data-from-month="2026-01"' in html
    assert 'data-to-month="2026-02"' in html
    assert 'data-period-en="Period 2026-01 – 2026-02"' in html
    assert "data-month=" not in html
    assert "JanPR" in html and "FebPR" in html and "MarPR" not in html
    assert "<td>J-1</td>" in html and "<td>J-2</td>" in html
    assert "<td>J-3</td>" not in html
    assert "Tỷ lệ hoàn thành ticket trong kỳ" in html


def test_html_single_month_keeps_month_period_label(tmp_path):
    rep = _report(tmp_path, months={"2026-01": ["J-1"]})
    path = write_html_report(rep, tmp_path / "reports")
    assert path == tmp_path / "reports" / "t-2026-01.html"
    html = path.read_text(encoding="utf-8")
    assert "Tháng 2026-01" in html
    assert 'data-period-en="Month 2026-01"' in html
    assert "Tỷ lệ hoàn thành ticket trong kỳ" in html
```

- [ ] **Step 2: Chạy test để xác nhận fail**

Run: `python -m pytest tests/test_html_report.py::test_html_range_report_shows_period_and_scope -v`
Expected: FAIL (file kỳ chưa sinh đúng tên / thiếu `Kỳ 2026-01 – 2026-02` / còn `data-month`)

- [ ] **Step 3: Implement trong `metrics/html_report.py`**

- Trong `EN`: sửa các text sau (giữ key):
  - `hero.cap`: `"Ticket completion rate this period"`; `hero.detail`: `"{closed}/{total} tickets from the period's list closed"`.
  - `repeated.lead`: `"... recurring groups this period ..."`; `repeated.empty`: `"No repeated comments this period."`.
  - `ov.in_list`: `"Tickets in the period's list"`; `ov.closed`: `"Tickets closed this period"`; `ov.pr_opened`: `"PRs opened this period"`; `ov.pr_merged`: `"PRs merged this period"`.
  - `retro.empty`: `"No automatic highlights this period."`.
  - Thêm `"meta.period": "Period {from} – {to}"` (giữ `meta.month`: `"Month {month}"`).
  - `RETRO_EN`: key `"Tỷ lệ hoàn thành ticket trong kỳ dưới 80%."` → `"Ticket completion rate this period is below 80%."`.
- Trong `_render_html`:
  - `from_month = report.get("from_month") or report.get("month", "")`; `to_month = report.get("to_month") or from_month`; `single = from_month == to_month`; `vi_period = f"Tháng {from_month}" if single else f"Kỳ {from_month} – {to_month}"`; `en_period = f"Month {from_month}" if single else f"Period {from_month} – {to_month}"`.
  - PR detail bounds: `start, _ = _month_bounds(from_month)`; `_, end = _month_bounds(to_month)`.
  - `<html ... data-team data-from-month="{_esc(from_month)}" data-to-month="{_esc(to_month)}" data-period-vi="{_esc(vi_period)}" data-period-en="{_esc(en_period)}">`; bỏ `data-month`.
  - `<title>Biên bản retro: {_esc(team)}, {_esc(vi_period)}</title>`.
  - Meta span: `{_t("meta.month", vi_period, month=from_month) if single else _t("meta.period", vi_period, **{"from": from_month, "to": to_month})}`.
  - `vi_month` → `vi_period`; `vi_hero` → `"{closed}/{total} ticket trong danh sách kỳ đã đóng"`.
  - VI defaults: `"Tỷ lệ hoàn thành ticket trong kỳ"`; `"Chưa có comment lặp lại trong kỳ này."`; `"Không có điểm nổi bật tự động trong kỳ này."`; repeated lead `"nhóm lặp lại trong kỳ này "`; các nhãn `"Ticket trong danh sách kỳ"`, `"Ticket đóng trong kỳ"`, `"PR mở trong kỳ"`, `"PR merge trong kỳ"` (cả 2 chỗ xuất hiện).
  - JS `applyLang`: title template EN `"Retro report: {{team}}, {{period}}"`, VI `"Biên bản retro: {{team}}, {{period}}"`; replace `{{period}}` bằng `root.dataset.periodEn` khi `en`, `root.dataset.periodVi` khi VI.
- `write_html_report`: `suffix = report["from_month"] if report["from_month"] == report["to_month"] else f"{report['from_month']}_{report['to_month']}"`; `name = filename or f"{report['team']}-{suffix}.html"`.

- [ ] **Step 4: Chạy test để xác nhận pass**

Run: `python -m pytest tests/test_html_report.py -q`
Expected: PASS toàn bộ file.

- [ ] **Step 5: Commit**

```bash
git add metrics/html_report.py tests/test_html_report.py
git commit -m "feat: show month-range period in HTML report"
```

---

### Task 5: Excel report theo kỳ

**Files:**
- Modify: `metrics/excel_report.py`
- Test: `tests/test_excel_report.py`

**Interfaces:**
- Consumes: `report["from_month"]`, `report["to_month"]`, `report["month_keys"]`, `report["trend"]`, `report["month_keys_by_month"]` từ Task 2.
- Produces: bounds kỳ cho Sheet 4/5/6; tên file `<team>-<from>_<to>.xlsx` (from == to → `<team>-<from>.xlsx`).

- [ ] **Step 1: Viết test**

Thêm vào `tests/test_excel_report.py`:

```python
def test_excel_range_report_covers_period(tmp_path):
    github = {
        "prs": [
            {"source": "github", "repo": "o/r", "number": 1, "title": "J-1 fix",
             "branch": "j-1", "author": "alice", "state": "closed",
             "created": "2026-01-02T00:00:00Z", "merged_at": "2026-01-03T00:00:00Z"},
            {"source": "github", "repo": "o/r", "number": 2, "title": "J-2 fix",
             "branch": "j-2", "author": "alice", "state": "closed",
             "created": "2026-02-02T00:00:00Z", "merged_at": "2026-02-03T00:00:00Z"},
            {"source": "github", "repo": "o/r", "number": 3, "title": "J-3 fix",
             "branch": "j-3", "author": "alice", "state": "open",
             "created": "2026-03-02T00:00:00Z", "merged_at": None},
        ],
        "pr_comments": [
            {"source": "github", "repo": "o/r", "pr_number": 1, "kind": "review_comment",
             "author": "b", "created": "2026-01-02T01:00:00Z", "body": "must fix"},
            {"source": "github", "repo": "o/r", "pr_number": 2, "kind": "review_comment",
             "author": "b", "created": "2026-02-02T01:00:00Z", "body": "LGTM"},
            {"source": "github", "repo": "o/r", "pr_number": 3, "kind": "review_comment",
             "author": "b", "created": "2026-03-02T01:00:00Z", "body": "minor"},
        ],
    }
    jira = {
        "tickets": [
            {"source": "jira", "key": "J-1", "project": "J", "title": "T1",
             "status": "Done", "status_category": "done", "type": "Story",
             "created": "2026-01-01T00:00:00Z", "updated": "2026-01-03T00:00:00Z",
             "closed": "2026-01-03T00:00:00Z"},
            {"source": "jira", "key": "J-2", "project": "J", "title": "T2",
             "status": "Done", "status_category": "done", "type": "Story",
             "created": "2026-02-01T00:00:00Z", "updated": "2026-02-03T00:00:00Z",
             "closed": "2026-02-03T00:00:00Z"},
            {"source": "jira", "key": "J-3", "project": "J", "title": "T3",
             "status": "Open", "status_category": "open", "type": "Story",
             "created": "2026-03-01T00:00:00Z", "updated": "2026-03-01T00:00:00Z",
             "closed": None},
        ],
        "ticket_comments": [
            {"source": "jira", "ticket_key": "J-1", "author": "a",
             "created": "2026-01-02T02:00:00Z", "body": "実装しました"},
            {"source": "jira", "ticket_key": "J-2", "author": "a",
             "created": "2026-02-02T02:00:00Z", "body": "test passed"},
            {"source": "jira", "ticket_key": "J-3", "author": "a",
             "created": "2026-03-02T02:00:00Z", "body": "bug"},
        ],
    }
    rep = _report(
        tmp_path, month="2026-01", to_month="2026-02",
        months={"2026-01": ["J-1"], "2026-02": ["J-2"], "2026-03": ["J-3"]},
        github=github, jira=jira,
    )
    path = write_excel_report(rep, tmp_path / "reports")
    assert path == tmp_path / "reports" / "t-2026-01_2026-02.xlsx"

    wb = load_workbook(path)
    assert wb.sheetnames == SHEET_NAMES
    assert [r[0] for r in _rows(wb["1 Ticket"])] == ["J-1", "J-2"]
    assert [r[:2] for r in _rows(wb["2 Ticket theo tháng"])] == [
        ["2026-01", "J-1"], ["2026-02", "J-2"],
    ]
    assert [r[0] for r in _rows(wb["3 Nhật ký comment"])] == ["J-1", "J-2"]
    assert [r[7] for r in _rows(wb["4 PR x Ticket"])] == ["J-1", "J-2"]
    assert len(_rows(wb["5 Comment"])) == 4
    assert _rows(wb["6 Phân loại comment"])[-1][-1] == 4
```

- [ ] **Step 2: Chạy test để xác nhận fail**

Run: `python -m pytest tests/test_excel_report.py::test_excel_range_report_covers_period -v`
Expected: FAIL (`KeyError: 'month'` hoặc sai tên file)

- [ ] **Step 3: Implement trong `metrics/excel_report.py`**

- Thêm helper `_period_bounds(report)`: `start, _ = _month_bounds(report["from_month"])`; `_, end = _month_bounds(report["to_month"])`; trả `(start, end)`.
- `_pr_ticket_rows` và `_month_comment_items`: thay `_month_bounds(report["month"])` bằng `_period_bounds(report)`.
- `write_excel_report`: `suffix = report["from_month"] if report["from_month"] == report["to_month"] else f"{report['from_month']}_{report['to_month']}"`; `name = filename or f"{report['team']}-{suffix}.xlsx"`.
- Không đổi sheet/header/table/safety; Sheet 1/3 dùng `report["month_keys"]` sẵn có; Sheet 2 dùng `trend` sẵn có.

- [ ] **Step 4: Chạy test để xác nhận pass**

Run: `python -m pytest tests/test_excel_report.py -q`
Expected: PASS toàn bộ file.

- [ ] **Step 5: Commit**

```bash
git add metrics/excel_report.py tests/test_excel_report.py
git commit -m "feat: scope Excel report to selected month range"
```

---

### Task 6: Docs + verification end-to-end

**Files:**
- Modify: `README.md`, `CLAUDE.md`

**Interfaces:**
- Consumes: CLI/flags/report semantics từ Task 1–5.
- Produces: tài liệu đúng; xác nhận full suite + demo 12 tháng.

- [ ] **Step 1: Cập nhật `README.md`**

- Mục "Chạy → 2. Chạy báo cáo":
  - Thêm ví dụ:
    ```bash
    .venv/Scripts/python report.py --team team-a                                  # mặc định: toàn bộ data (dải tháng từ tickets-YYYY-MM.csv)
    .venv/Scripts/python report.py --team team-a --from-month 2026-01 --to-month 2026-12
    .venv/Scripts/python report.py --team team-a --month 2026-12                  # báo cáo 1 tháng như cũ
    ```
  - Mô tả: `--from-month`/`--to-month` (env `FROM_MONTH`/`TO_MONTH`) là kỳ inclusive; không cờ tháng = dải từ tháng đầu đến tháng cuối có file `teams/<team>/tickets-YYYY-MM.csv` (không có file nào → tháng hiện tại); chỉ một đầu → đầu còn lại lấy từ dải CSV; `--month` (env `MONTH`) là báo cáo 1 tháng và không dùng chung với `--from-month`/`--to-month`.
  - Output: 1 tháng `reports/<team>-<YYYY-MM>.html/.xlsx` (như cũ); kỳ `reports/<team>-<from>_<to>.html/.xlsx`.
- Mục "3. Báo cáo HTML và Excel": nói thêm báo cáo kỳ tổng hợp metric trên toàn kỳ, nhãn "Kỳ … – …", bảng chi tiết gồm ticket/PR của cả kỳ; báo cáo 1 tháng giữ trend 6 tháng như trước.
- Mục "Cách đọc số liệu": thêm bullet **Kỳ báo cáo**: chế độ 1 tháng giữ nguyên (trend `prev_months+1`, retro so tháng trước); chế độ kỳ: scope ticket = hợp danh sách các tháng trong kỳ (dedupe), PR/comment lọc theo ngày trong kỳ, `current` tổng hợp trên biên kỳ, trend = các tháng trong kỳ, retro chỉ rule tuyệt đối (không so kỳ trước).
- Mục Design: thêm `docs/superpowers/specs/2026-12-28-range-report-design.md`.

- [ ] **Step 2: Cập nhật `CLAUDE.md`**

- Architecture step 2 / Data flow: `build_team_report(team, from_month, to_month=None, ...)`; `to_month is None` = single-month legacy (trend `months_window(from_month, prev_months+1)`, scope tháng, retro so tháng trước); `to_month` có = range mode (scope = các tháng trong kỳ, trend = các tháng kỳ, `current` tổng hợp trên `[đầu from, đầu tháng sau to)`, `retro` `prev=None`). Report trả `from_month`, `to_month`, `months` (bỏ `month`); `month_keys` = scope kỳ; `month_keys_by_month` = trend months.
- Key rules: thêm bullet **Report period & CLI**: `--month` (1 tháng), `--from-month`/`--to-month` (kỳ); không cờ = dải `config.available_months` (CSV `tickets-YYYY-MM.csv`, fallback tháng hiện tại); suffix tên file `from` khi `from == to` ngược lại `from_to`; HTML/Excel lấy bounds từ `from_month`/`to_month`, Sheet 2 từ `trend`; chữ "kỳ"/"period" dùng chung, header/title "Tháng/Month" khi 1 tháng.
- Docs/design list không cần đổi (glob `docs/superpowers/specs/`).

- [ ] **Step 3: Chạy full test suite**

Run: `python -m pytest -q`
Expected: toàn bộ test PASS (khoảng 100+ test).

- [ ] **Step 4: Kiểm tra end-to-end với demo 12 tháng**

```bash
rm -rf /tmp/pm-demo && python make_demo_data.py --out /tmp/pm-demo --teams 1 --months 12 --seed 42
DATA_DIR=/tmp/pm-demo/raw TEAMS_PATH=/tmp/pm-demo/teams.yml TEAMS_DIR=/tmp/pm-demo/teams PROCESSED_DIR=/tmp/pm-demo/processed REPORTS_DIR=/tmp/pm-demo/reports python report.py --team team-1
DATA_DIR=/tmp/pm-demo/raw TEAMS_PATH=/tmp/pm-demo/teams.yml TEAMS_DIR=/tmp/pm-demo/teams PROCESSED_DIR=/tmp/pm-demo/processed REPORTS_DIR=/tmp/pm-demo/reports python report.py --team team-1 --month 2026-12
```
Expected:
- Lần 1 in `Kỳ: 2026-01 – 2026-12`; có `/tmp/pm-demo/reports/team-1-2026-01_2026-12.html` và `.xlsx`.
- Lần 2 in `Tháng: 2026-12`; có `/tmp/pm-demo/reports/team-1-2026-12.html` và `.xlsx`.

- [ ] **Step 5: Commit**

```bash
git add README.md CLAUDE.md
git commit -m "docs: document month-range reports and CLI flags"
```

---

## Self-check sau khi viết

- Spec coverage: `available_months` (Task 1), range mode + report fields + retro wording (Task 2), CLI flags/default/validation (Task 3), HTML period/labels/bounds (Task 4), Excel bounds/filename (Task 5), docs + demo verification (Task 6).
- Kiểu dữ liệu: `build_team_report(team, from_month, to_month=None, ...)`; report `from_month`/`to_month`/`months`; rewrite `report["month"]` ở html/excel đều nằm trong Task 4/5 trước khi CLI/HTML/Excel test chạy.
- Review Focus 1–5 đều có test tương ứng ở Task 2–5.

