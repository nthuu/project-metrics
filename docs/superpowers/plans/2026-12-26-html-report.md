# HTML Report & Demo Data Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Sinh file HTML tự chứa (chart SVG + bảng sort/filter, không CDN, không server) cho từng team/tháng từ `report`, thêm script sinh data giả để chạy thử notebook và report, và nối HTML report vào notebook.

**Architecture:** Module mới `metrics/html_report.py` chỉ nhận dict `report` từ `build_team_report` và render chuỗi HTML (CSS/JS/SVG inline; mọi text escape). `make_demo_data.py` sinh bộ raw JSON + `teams.yml` + CSV tháng vào thư mục riêng để pipeline chạy end-to-end. Notebook gọi `write_html_report(report, REPORTS_DIR)` cạnh `write_processed_csvs`.

**Tech Stack:** Python 3.12, pandas, chuẩn `html.escape` (không thêm dependency).

**Spec:** `docs/superpowers/specs/2026-12-26-html-report-design.md`

## Global Constraints

- HTML là một file duy nhất, tự chứa: không `http://`/`https://`, không `<script src`, không `<link>`, không CDN; mở offline bằng `file://` phải xem được.
- Mọi text từ dữ liệu (comment, ticket, retro, tên team) escape HTML; không text thô chèn vào `<script>`.
- Một file = một team + một tháng; mặc định `reports/<team>-<YYYY-MM>.html`.
- `reports/` và `demo/` git-ignored.
- Không thêm dependency mới; không đụng tới fetch/connector.
- Giá trị `None`/NaN hiển thị `—`.
- Data giả deterministic theo seed.

## Review Focus

1. Text không tin cậy chứa `<script>`, `<img onerror>`, dấu `</script>`, `=cmd()` phải được escape, không thành thẻ/script thật (Task 1).
2. Giá trị thiếu (`None`, NaN) không lộ chuỗi `None`/`nan` vào trang, hiển thị `—` (Task 1).
3. Thư mục output chưa tồn tại / tên file tùy chỉnh → tạo thư mục, trả `Path` đúng (Task 1).
4. Comment/ticket text rất dài hoặc nhiều dòng → không vỡ trang, vẫn escape (Task 1).
5. Generator data giả deterministic, chạy trọn pipeline report → CSV → HTML cho mọi team/tháng, và đủ 7 nhãn comment (Task 3).

---

### Task 1: `metrics/html_report.py`

**Files:**
- Create: `metrics/html_report.py`
- Test: `tests/test_html_report.py`

**Interfaces:**
- Consumes: `report` dict từ `metrics.report.build_team_report` với keys `team`, `month`, `current` (`pr`, `comments`, `tickets`), `trend`, `retro`, `examples`, `frames` (`tickets`, `prs`, `pr_comments`, `ticket_comments`); hằng `OPEN_LONG_DAYS` (`metrics.report`), `DIFFICULTY_LOW`, `DIFFICULTY_HIGH` (`metrics.difficulty`), `LABELS` (`metrics.classify`).
- Produces: `write_html_report(report: dict, out_dir="reports", filename: str | None = None) -> Path` — tạo `out_dir` nếu chưa có, ghi `filename or f"{report['team']}-{report['month']}.html"`, trả `Path`.
- Trước khi viết code chart: load skill `dataviz` để chọn cách trình bày chart (SVG thuần, không CDN).

- [ ] **Step 1: Viết test** `tests/test_html_report.py`

```python
import json
from pathlib import Path

from metrics.html_report import write_html_report
from tests.test_report import _report


def test_write_html_report_self_contained(tmp_path):
    github = {
        "prs": [{
            "source": "github", "repo": "o/r", "number": 1, "title": "J-1 fix",
            "branch": "j-1", "author": "alice", "state": "closed",
            "created": "2026-01-02T00:00:00Z", "merged_at": "2026-01-02T12:00:00Z",
            "closed_at": "2026-01-02T12:00:00Z", "additions": 10, "deletions": 20,
        }],
        "pr_comments": [{
            "source": "github", "repo": "o/r", "pr_number": 1, "kind": "review_comment",
            "author": "bob", "created": "2026-01-02T02:00:00Z", "body": "must fix",
        }],
    }
    jira = {
        "tickets": [{
            "source": "jira", "key": "J-1", "project": "J", "type": "Story",
            "title": "Fix login", "status": "Done", "status_category": "done",
            "created": "2026-01-01T00:00:00Z", "updated": "2026-01-03T00:00:00Z",
            "closed": "2026-01-03T00:00:00Z",
        }],
        "ticket_comments": [{
            "source": "jira", "ticket_key": "J-1", "author": "a",
            "created": "2026-01-02T00:00:00Z", "body": "バグです",
        }],
    }
    rep = _report(tmp_path, months={"2026-01": ["J-1"]}, github=github, jira=jira)
    path = write_html_report(rep, tmp_path / "reports")
    assert path == tmp_path / "reports" / "t-2026-01.html"
    html = path.read_text(encoding="utf-8")
    assert html.lower().startswith("<!doctype html>")
    assert "t" in html and "2026-01" in html
    assert "must fix" in html and "バグです" in html
    assert "<svg" in html
    assert "http://" not in html and "https://" not in html
    assert "<script src" not in html and "<link" not in html
    for anchor in ('id="overview"', 'id="pr"', 'id="comments"',
                   'id="tickets"', 'id="trend"', 'id="retro"', 'id="detail"'):
        assert anchor in html


def test_html_report_escapes_untrusted_text(tmp_path):
    github = {
        "prs": [{
            "source": "github", "repo": "o/r", "number": 1,
            "title": "<img src=x onerror=alert(1)>", "branch": "j-1",
            "author": "alice", "created": "2026-01-02T00:00:00Z", "state": "open",
        }],
        "pr_comments": [{
            "source": "github", "repo": "o/r", "pr_number": 1, "kind": "review_comment",
            "author": "bob", "created": "2026-01-02T02:00:00Z",
            "body": "<script>alert(1)</script> =cmd()\n" + "x" * 5000,
        }],
    }
    rep = _report(tmp_path, months={"2026-01": []}, github=github)
    html = write_html_report(rep, tmp_path / "reports").read_text(encoding="utf-8")
    assert "<script>alert(1)</script>" not in html
    assert "<img src=x" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "&lt;img src=x onerror=alert(1)&gt;" in html
    assert "x" * 100 in html


def test_html_report_handles_missing_values(tmp_path):
    rep = _report(tmp_path, months={"2026-01": ["J-1"]})
    path = write_html_report(rep, tmp_path / "nested" / "out", filename="custom.html")
    assert path == tmp_path / "nested" / "out" / "custom.html"
    html = path.read_text(encoding="utf-8")
    assert "—" in html
    assert ">None<" not in html and ">nan<" not in html
    assert "Chưa có dữ liệu" in html
```

- [ ] **Step 2: Chạy test fail**

Run: `.venv/Scripts/python -m pytest tests/test_html_report.py -v`
Expected: FAIL `ModuleNotFoundError: No module named 'metrics.html_report'`

- [ ] **Step 3: Viết `metrics/html_report.py`**

Interface và thành phần bắt buộc:
- `write_html_report(report, out_dir="reports", filename=None) -> Path`; helper nội bộ `_esc(v) -> str` (`html.escape(str(v), quote=True)`), `_fmt(v, digits=2) -> str` (`None`/NaN/NaN float → `"&#8212;"` hoặc ký tự `—`; số dạng `f"{v:.{digits}f}"` hoặc `f"{v:g}"`), `_svg_bar(items: dict[str, float]) -> str`, `_svg_line(months: list[str], values: list[float|None]) -> str`, `_table(headers: list[str], rows: list[list[str]], css_class: str = "") -> str`, `_render_html(report) -> str`.
- Template một cột tiếng Việt, inline `<style>` + `<script>` (JS thuần sort/filter bảng có `class="filter-table"`: click `th` để sort, `<input class="table-filter">` lọc dòng theo text), không URL ngoài.
- Mục theo thứ tự với `id`: `overview` (KPI cards + bảng dòng chảy PR: median merge/first review/comments per PR/PR size), `pr` (hoặc gộp KPI/PR; nếu gộp giữ đủ anchor `id="pr"` trên section dòng chảy PR), `comments` (bar chart 7 nhãn từ `current["comments"]["counts"]`, tỷ lệ blocker/major + unclassified, bảng `examples` ẩn tác giả), `tickets` (bar chart độ khó `low/medium/high`, bảng `difficulty_breakdown`, ngưỡng `DIFFICULTY_LOW/HIGH`, `type_counts`, `status_counts`, `open_too_long` với `OPEN_LONG_DAYS`, `median_lead_days`, `median_ticket_to_merge_days`, `tickets_with_blocker_ratio`, `median_prs_per_ticket`, `closed_per_member`, completion), `trend` (`_svg_line` cho `blocker_major_ratio` và `median_merge_hours` từ `report["trend"]`, bảng số từng tháng), `retro` (bullet `report["retro"]`, nếu rỗng hiện câu "Không có điểm nổi bật tự động trong tháng này.", kèm ghi chú heuristic), `detail` (`frames["tickets"]`: key/type/status/points/difficulty_level/difficulty_score/closed; `frames["prs"]`: repo/number/title/state/created/merged_at/ticket_keys — dùng `_esc` cho mọi ô).
- Bảng rỗng (`frames` empty, counts 0) hiện dòng "Chưa có dữ liệu" trong bảng/section tương ứng.
- `retro`, `examples`, tên team, ticket title đều qua `_esc`.

- [ ] **Step 4: Chạy test pass**

Run: `.venv/Scripts/python -m pytest tests/test_html_report.py -v` → Expected: 3 passed.

- [ ] **Step 5: Commit**

```bash
git add metrics/html_report.py tests/test_html_report.py
git commit -m "feat: add self-contained HTML team report"
```

---

### Task 2: Nối HTML report vào notebook + gitignore + docs

**Files:**
- Modify: `analysis.ipynb` (cell import/tham số, cell export cuối), `tests/test_notebook_smoke.py`, `.gitignore`, `README.md`, `CLAUDE.md`

**Interfaces:**
- Consumes: `write_html_report(report, out_dir)` từ Task 1.

- [ ] **Step 1: Cập nhật smoke test trước (đỏ)**

Trong `tests/test_notebook_smoke.py`: thêm `"REPORTS_DIR": str(tmp_path / "reports")` vào env truyền cho nbconvert, và sau khi kiểm tra CSV thêm:

```python
    report_html = tmp_path / "reports" / "team-a-2026-01.html"
    assert report_html.exists()
    text = report_html.read_text(encoding="utf-8")
    assert "<svg" in text and "team-a" in text
```

Run: `.venv/Scripts/python -m pytest tests/test_notebook_smoke.py -v` → Expected: FAIL (chưa có file HTML).

- [ ] **Step 2: Sửa notebook**

Cell import/tham số (cell index 1): thêm `from metrics.html_report import write_html_report` và `REPORTS_DIR = Path(os.getenv("REPORTS_DIR", "reports"))`.
Cell export (cell index 8) sau `write_processed_csvs`:

```python
html_path = write_html_report(report, REPORTS_DIR)
print(f"Đã ghi HTML: {html_path}")
```

- [ ] **Step 3: Chạy smoke test pass**

Run: `.venv/Scripts/python -m pytest tests/test_notebook_smoke.py -v` → Expected: 1 passed.

- [ ] **Step 4: Cập nhật `.gitignore`, README, CLAUDE.md**

`.gitignore`: thêm `reports/` và `demo/`.
`README.md`: thêm mục HTML report (mỗi lần chạy notebook sinh `reports/<team>-<YYYY-MM>.html`, mở trực tiếp browser, biến `REPORTS_DIR`) và mục Data giả (lệnh `python make_demo_data.py --out demo`, chạy notebook với `DATA_DIR=demo/raw TEAMS_PATH=demo/teams.yml TEAMS_DIR=demo/teams`).
`CLAUDE.md`: thêm 1 dòng notebook gọi `write_html_report` + thư mục `reports/`, `demo/` git-ignored; command demo generator (sẽ hoàn tất ở Task 3).

- [ ] **Step 5: Commit**

```bash
git add analysis.ipynb tests/test_notebook_smoke.py .gitignore README.md CLAUDE.md
git commit -m "feat: generate HTML report from notebook"
```

---

### Task 3: `make_demo_data.py`

**Files:**
- Create: `make_demo_data.py`
- Test: `tests/test_demo_data.py`

**Interfaces:**
- Consumes: `metrics.config.months_window`.
- Produces:
  - `generate_demo_data(out_dir, teams: int = 2, months: int = 6, seed: int = 42, end_month: str | None = None) -> dict` — `end_month` mặc định tháng hiện tại `YYYY-MM`; ghi `out_dir/teams.yml`, `out_dir/teams/<team>/tickets-<YYYY-MM>.csv`, `out_dir/raw/{github,jira,azure,backlog}.json`; trả `{"teams": [tên...], "months": [YYYY-MM...]}` tăng dần.
  - `main(argv=None)` — flags `--out` (mặc định `demo`), `--teams` (2), `--months` (6), `--seed` (42), `--end-month`.

- [ ] **Step 1: Viết test** `tests/test_demo_data.py`

```python
from metrics.classify import LABELS
from metrics.config import load_teams, team_size
from metrics.html_report import write_html_report
from metrics.report import build_team_report, write_processed_csvs


def test_demo_data_deterministic(tmp_path):
    from make_demo_data import generate_demo_data

    info1 = generate_demo_data(tmp_path / "a", teams=2, months=3, seed=7, end_month="2026-03")
    info2 = generate_demo_data(tmp_path / "b", teams=2, months=3, seed=7, end_month="2026-03")
    assert info1 == info2 == {"teams": ["team-1", "team-2"], "months": ["2026-01", "2026-02", "2026-03"]}
    for name in ("github.json", "jira.json", "azure.json", "backlog.json"):
        assert (tmp_path / "a" / "raw" / name).read_text(encoding="utf-8") == \
            (tmp_path / "b" / "raw" / name).read_text(encoding="utf-8")


def test_demo_data_runs_full_pipeline(tmp_path):
    from make_demo_data import generate_demo_data

    out = tmp_path / "demo"
    info = generate_demo_data(out, teams=2, months=3, seed=7, end_month="2026-03")
    teams = load_teams(out / "teams.yml")
    assert len(teams) == 2
    assert team_size(teams["team-1"]) != team_size(teams["team-2"])
    assert "<script>" in (out / "raw" / "github.json").read_text(encoding="utf-8")

    seen_labels = set()
    for team in info["teams"]:
        for ym in info["months"]:
            rep = build_team_report(
                team, ym, data_dir=out / "raw",
                teams_path=out / "teams.yml", teams_dir=out / "teams",
            )
            seen_labels |= {k for k, v in rep["current"]["comments"]["counts"].items() if v > 0}
            assert rep["current"]["tickets"]["in_list"] > 0
        write_processed_csvs(rep, tmp_path / "processed")
        html_path = write_html_report(rep, tmp_path / "reports")
        assert html_path.exists()
        assert "http://" not in html_path.read_text(encoding="utf-8")

    assert seen_labels >= set(LABELS[:-1])  # cả 6 nhãn có nghĩa được sinh
```

- [ ] **Step 2: Chạy test fail**

Run: `.venv/Scripts/python -m pytest tests/test_demo_data.py -v`
Expected: FAIL `ModuleNotFoundError: No module named 'make_demo_data'`

- [ ] **Step 3: Viết `make_demo_data.py`**

Dùng `random.Random(seed)`; team `team-i` (`i` từ 1..`teams`), số member xoay vòng `[3, 6, 4, 5][...]`; repo `demo-org/team-<i>-repo`; Jira project `T<i>`, Backlog project `B<i>`; Azure repo `team-<i>-repo`. Ghi `teams.yml` đúng format hiện tại (`members`, `azure.repos`, `github.repos`, `backlog.projects`, `jira.projects`).

Với mỗi team, mỗi tháng (`months_window(end_month, months)`):
- Sinh 4-6 ticket keys (`T<i>-<seq>` Jira, `B<i>-<seq>` Backlog); CSV tháng chứa đúng các key đó.
- Raw tickets (schema giống `metrics.normalize.TICKET_COLUMNS`): type `Story`/`Bug`/`Task` + thỉnh thoảng `Epic`/`Sub-task`; `status_category` done/open; `closed` khi done; `points` 1-8 (đôi khi `None`); `title` bình thường; 1 ticket mở từ tháng trước chưa đóng (quá 30 ngày) để `open_too_long > 0`; 1 ticket `status_category` open từ lần trước; backlog status id 3/4 cho done, 1/2 open; ngoài ra thêm 1 ticket Jira không nằm trong CSV tháng nào (bị scope loại).
- Raw PRs (github + azure xen kẽ, schema `PR_COLUMNS`): title/branch chứa ticket key (có case thường, có 2 key, có PR không key); `state` closed (có `merged_at`) hoặc open; kích thước ngẫu nhiên; Azure để `additions`/`deletions`/`files_changed`/`commits_count` `None`.
- Comments PR (schema `PR_COMMENT_COLUMNS` + `is_bot` không cần, normalize tự tính): mỗi PR 1-4 comment bởi member team; body chọn từ pool tiếng Nhật + Anh phủ đủ 7 nhãn (`must fix`, `この部分は必須です`, `バグがあります`, `minor suggestion`, `軽微な改善`, `nit: typo`, `誤字があります`, `Why this change?`, `なぜですか`, `LGTM`, `ありがとうございます`, thêm câu không khớp để ra `unclassified`); chèn 1 comment bot `dependabot[bot]` body `"bug"`, 1 `review_summary` body `""` (approve), 1 comment chứa `"<script>alert(1)</script>"`, 1 comment bắt đầu `"=cmd()"`.
- Ticket comments: 0-2 mỗi ticket từ pool tương tự.

Đảm bảo ít nhất một tháng/team có completion < 0.8 (để retro có dòng) — ví dụ tháng cuối để 1 ticket open quá hạn.

- [ ] **Step 4: Chạy test pass**

Run: `.venv/Scripts/python -m pytest tests/test_demo_data.py -v` → Expected: 2 passed. Chạy nhanh CLI: `.venv/Scripts/python make_demo_data.py --out demo --teams 2 --months 2 --seed 1` rồi kiểm tra có `demo/teams.yml`.

- [ ] **Step 5: Commit**

```bash
git add make_demo_data.py tests/test_demo_data.py
git commit -m "feat: add deterministic demo data generator"
```

---

## Self-check sau khi viết

- Spec coverage: `write_html_report` + nội dung/tự chứa/escape/None (Task 1), notebook + gitignore + docs (Task 2), `make_demo_data.py` + test pipeline (Task 3). Không còn khoảng trống.
- Interface nhất quán: `write_html_report(report, out_dir, filename=None) -> Path` dùng ở Task 1, 2, 3; `generate_demo_data(...) -> {"teams", "months"}` dùng trong test Task 3.
