# PR Ticket Supplement Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ticket ID nhắc trong PR hoạt động trong tháng được fetch bổ sung từ Backlog/Jira và được tính như ticket của tháng đó trong báo cáo.

**Architecture:** `fetch.py` chạy nguồn PR trước, trích key từ `title`/`description`/`branch` của PR có `created` hoặc `merged_at` trong `--from..--to`, cộng vào tập key gửi cho `fetch_backlog`/`fetch_jira`. `metrics/report.py` gắn key vào PR trước khi tính `month_keys`, cộng key của PR active trong từng tháng vào danh sách ticket tháng; pipeline scope/comment/difficulty/metrics hiện có tự xử lý phần còn lại.

**Tech Stack:** Python 3.12, pandas, requests, pytest.

**Spec:** `docs/superpowers/specs/2026-12-27-pr-ticket-supplement-design.md`

## Global Constraints

- PR "hoạt động trong tháng" = `created` hoặc `merged_at` trong `[đầu tháng, đầu tháng sau)` (UTC).
- Danh sách ticket tháng = key CSV tháng ∪ key gắn với PR active trong tháng, dedupe, uppercase.
- Ticket bổ sung vào `in_list` như ticket CSV; đóng trước tháng vẫn tính mẫu số nhưng không `closed_in_month`.
- Không đổi CSV tháng, không đổi logic classify/difficulty, không đổi rule nhận key (`metrics.join.extract_ticket_keys` + project prefix team).
- Key không fetch được vẫn nằm trong danh sách tháng, không crash.
- `--team` vẫn giới hạn team/project prefix/ticket CSV theo team được chọn.
- Commit theo từng task; cuối task chạy `.venv/Scripts/python -m pytest -q`.

## Review Focus

- PR tạo trước `--from` nhưng merge trong `--from..--to` vẫn phải bổ sung key; PR tạo trước `--from` không merge/không hoạt động trong khoảng thì không. (Test helper `test_pr_ticket_keys_extracts_active_pr_keys` Task 1.)
- PR biên tháng: `created`/`merged_at` đúng `YYYY-MM-01T00:00:00Z` tính tháng đó; đúng đầu tháng sau không tính tháng trước. (Test `test_report_supplements_tickets_from_active_prs` Task 2.)
- Key có prefix không thuộc `backlog_projects ∪ jira_projects` của team bị bỏ qua, không pass sang fetch/report. (Test helper Task 1.)
- Key trùng CSV tháng không làm tăng `in_list` (dedupe). (Test Task 2.)
- Key được PR tham chiếu nhưng không có record ticket trong raw (fetch lỗi/404) vẫn vào danh sách tháng và không crash. (Test Task 2.)
- PR chỉ có comment trong tháng (không tạo/không merge) không bổ sung key. (Test helper Task 1.)

---

### Task 1: `fetch.py` bổ sung ticket key từ PR

**Files:**
- Modify: `fetch.py` (import `extract_ticket_keys`, helper `_pr_ticket_keys`, `main()`)
- Test: `tests/test_fetch.py`

**Interfaces:**
- Consumes: `metrics.join.extract_ticket_keys(text: str, project_keys: Iterable[str]) -> set[str]`; `_parse_ts(value) -> dt.datetime | None`; `fetch_window(since, until) -> (cutoff, end_excl)` (đã có trong `fetch.py`).
- Produces: `_pr_ticket_keys(prs: list[dict], project_keys, cutoff: dt.datetime, end_excl: dt.datetime) -> set[str]` trong `fetch.py`.
- `main()` giữ nguyên CLI; nguồn PR (`azure`, `github`) chạy trước nguồn ticket (`backlog`, `jira`) bất kể thứ tự `--sources`; nguồn chưa biết → `parser.error`.

- [ ] **Step 1: Write failing tests** trong `tests/test_fetch.py`:

```python
def test_pr_ticket_keys_extracts_active_pr_keys():
    import datetime as dt

    cutoff = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
    end = dt.datetime(2026, 2, 1, tzinfo=dt.timezone.utc)
    prs = [
        {"title": "J-9 fix", "description": "see B-2", "branch": "feature/J-3",
         "created": "2026-01-05T00:00:00Z", "merged_at": None},
        {"title": "J-8", "description": "", "branch": "b",
         "created": "2025-12-20T00:00:00Z", "merged_at": "2026-01-02T00:00:00Z"},
        {"title": "J-7", "description": "", "branch": "b",
         "created": "2025-12-20T00:00:00Z", "merged_at": None},
        {"title": "J-6 boundary", "description": "", "branch": "b",
         "created": "2026-02-01T00:00:00Z", "merged_at": None},
        {"title": "J-5 boundary", "description": "", "branch": "b",
         "created": "2026-01-01T00:00:00Z", "merged_at": None},
        {"title": "X-1 unknown prefix", "description": "", "branch": "b",
         "created": "2026-01-10T00:00:00Z", "merged_at": None},
    ]
    assert fetch._pr_ticket_keys(prs, ["J", "B"], cutoff, end) == {
        "J-9", "B-2", "J-3", "J-8", "J-5",
    }


def test_main_supplements_ticket_keys_from_prs(tmp_path, monkeypatch):
    teams = tmp_path / "teams.yml"
    teams.write_text(
        "teams:\n"
        "  a:\n"
        "    members: [{name: x}]\n"
        "    github: {repos: [o/r]}\n"
        "    jira: {projects: [J]}\n",
        encoding="utf-8",
    )
    tdir = tmp_path / "teams" / "a"
    tdir.mkdir(parents=True)
    (tdir / "tickets-2026-01.csv").write_text("key\nJ-1\n", encoding="utf-8")
    pr = {"number": 1, "title": "Fix J-9", "description": "", "branch": "b",
          "created": "2026-01-05T00:00:00Z", "merged_at": None, "state": "open"}
    seen = {}

    def fake_github(repos, since, until, token, *, orgs=()):
        return {"prs": [pr], "pr_comments": []}

    def fake_jira(projects, keys, since, until, base_url, email, token,
                  story_points_field=None):
        seen["keys"] = set(keys)
        return {"tickets": [], "ticket_comments": []}

    monkeypatch.setattr(fetch, "fetch_github", fake_github)
    monkeypatch.setattr(fetch, "fetch_jira", fake_jira)
    monkeypatch.setenv("GITHUB_TOKEN", "tok")
    monkeypatch.setenv("JIRA_BASE_URL", "https://jira.example")
    monkeypatch.setenv("JIRA_EMAIL", "e@x")
    monkeypatch.setenv("JIRA_API_TOKEN", "tok")
    fetch.main([
        "--sources", "jira,github", "--team", "a",
        "--from", "2026-01-01", "--to", "2026-01-31",
        "--teams", str(teams), "--teams-dir", str(tmp_path / "teams"),
        "--out", str(tmp_path / "raw"),
    ])
    assert seen["keys"] == {"J-1", "J-9"}
    assert (tmp_path / "raw" / "github.json").exists()
    assert (tmp_path / "raw" / "jira.json").exists()
```

- [ ] **Step 2: Run tests, expect FAIL** (`AttributeError: module 'fetch' has no attribute '_pr_ticket_keys'` / KeyError `'J-9'` missing).

Run: `.venv/Scripts/python -m pytest tests/test_fetch.py::test_pr_ticket_keys_extracts_active_pr_keys tests/test_fetch.py::test_main_supplements_ticket_keys_from_prs -v`

- [ ] **Step 3: Implement trong `fetch.py`**

- Thêm `from metrics.join import extract_ticket_keys`.
- Thêm:
  `def _pr_ticket_keys(prs, project_keys, cutoff: dt.datetime, end_excl: dt.datetime) -> set[str]:`
  Duyệt từng PR; active nếu `_parse_ts(pr.get("created"))` hoặc `_parse_ts(pr.get("merged_at"))` nằm trong `[cutoff, end_excl)` (None bỏ qua); với PR active, union `extract_ticket_keys(pr.get(field), project_keys)` cho `field` in `("title", "description", "branch")`.
- Trong `main()`: tách `requested = [s.strip() for s in args.sources.split(",") if s.strip()]`; validate nguồn lạ → `parser.error(f"unknown source(s): ...")`; `pr_names = [s for s in requested if s in ("azure", "github")]`, `ticket_names = [s for s in requested if s in ("backlog", "jira")]`. Hàm `run(name)` gọi fetcher, ghi `out_dir/<name>.json`, in dòng `f"{name}: {counts} -> {path}"`, trả data. Chạy `pr_data = {name: run(name) for name in pr_names}`; tính `cutoff, end_excl = fetch_window(args.from_date, args.to_date)`, `project_keys = sorted(set(sources_cfg["backlog_projects"]) | set(sources_cfg["jira_projects"]))`; cộng `_pr_ticket_keys(data.get("prs") or [], project_keys, cutoff, end_excl)` vào `ticket_keys` (tập dùng chung closure cho fetcher ticket); sau đó `for name in ticket_names: run(name)`. Nếu chỉ có nguồn ticket hoặc chỉ nguồn PR, hành vi tương ứng như spec.

- [ ] **Step 4: Run tests**

Run: `.venv/Scripts/python -m pytest tests/test_fetch.py -q` — Expected: PASS toàn bộ.

- [ ] **Step 5: Commit**

```bash
git add fetch.py tests/test_fetch.py
git commit -m "feat: supplement ticket fetch keys from active PRs"
```

---

### Task 2: `report.py` tính ticket bổ sung vào danh sách tháng + docs

**Files:**
- Modify: `metrics/report.py` (`_pr_ticket_keys_in_month`, `build_team_report`)
- Test: `tests/test_report.py`
- Docs: `README.md`, `CLAUDE.md`

**Interfaces:**
- Consumes: `prs["ticket_keys"]` list key đã gắn bởi `metrics.join.attach_ticket_keys(prs, project_keys)`; `_month_bounds(ym) -> (pd.Timestamp, pd.Timestamp)` UTC.
- Produces: `_pr_ticket_keys_in_month(prs: pd.DataFrame, start, end) -> set[str]`; `build_team_report` trả `month_keys` đã gồm ticket bổ sung; `month_keys` cục bộ dùng cho `in_list`/completion và trend cũng đã gồm bổ sung.

- [ ] **Step 1: Write failing test** trong `tests/test_report.py`:

```python
def test_report_supplements_tickets_from_active_prs(tmp_path):
    github = {
        "prs": [
            {"source": "github", "repo": "o/r", "number": 1, "title": "J-2 fix",
             "branch": "j-2", "author": "alice", "state": "open",
             "created": "2026-01-05T00:00:00Z", "merged_at": None},
            {"source": "github", "repo": "o/r", "number": 2, "title": "J-4",
             "branch": "j-4", "author": "alice", "state": "closed",
             "created": "2025-12-10T00:00:00Z", "merged_at": "2025-12-12T00:00:00Z"},
            {"source": "github", "repo": "o/r", "number": 3, "title": "J-1",
             "branch": "j-1", "author": "alice", "state": "open",
             "created": "2026-01-01T00:00:00Z", "merged_at": None},
            {"source": "github", "repo": "o/r", "number": 4, "title": "chore",
             "branch": "c", "author": "alice", "state": "open",
             "created": "2026-01-05T00:00:00Z", "merged_at": None},
            {"source": "github", "repo": "o/r", "number": 5, "title": "J-6 old",
             "branch": "j-6", "author": "alice", "state": "open",
             "created": "2025-11-15T00:00:00Z", "merged_at": None},
        ],
        "pr_comments": [
            {"source": "github", "repo": "o/r", "pr_number": 5, "kind": "review_comment",
             "author": "bob", "created": "2026-01-10T00:00:00Z", "body": "looks good"},
        ],
    }
    jira = {
        "tickets": [
            {"source": "jira", "key": "J-1", "project": "J", "type": "Story",
             "status": "Done", "status_category": "done",
             "created": "2026-01-01T00:00:00Z",
             "updated": "2026-01-03T00:00:00Z", "closed": "2026-01-03T00:00:00Z"},
            {"source": "jira", "key": "J-2", "project": "J", "type": "Bug",
             "status": "Open", "status_category": "open",
             "created": "2025-12-20T00:00:00Z",
             "updated": "2025-12-20T00:00:00Z", "closed": None},
            {"source": "jira", "key": "J-4", "project": "J", "type": "Story",
             "status": "Done", "status_category": "done",
             "created": "2025-12-01T00:00:00Z",
             "updated": "2025-12-12T00:00:00Z", "closed": "2025-12-12T00:00:00Z"},
            {"source": "jira", "key": "J-0", "project": "J", "type": "Story",
             "status": "Open", "status_category": "open",
             "created": "2025-12-01T00:00:00Z",
             "updated": "2025-12-01T00:00:00Z", "closed": None},
        ],
        "ticket_comments": [
            {"source": "jira", "ticket_key": "J-2", "author": "bob",
             "created": "2026-01-06T00:00:00Z", "body": "must fix"},
        ],
    }
    rep = _report(
        tmp_path, prev_months=1,
        months={"2025-12": ["J-0"], "2026-01": ["J-1"]},
        github=github, jira=jira,
    )
    assert rep["month_keys"] == {"J-1", "J-2"}
    tic = rep["current"]["tickets"]
    assert tic["in_list"] == 2
    assert tic["completion_rate"] == 0.5
    assert rep["current"]["comments"]["counts"]["blocker"] == 1
    assert sum(tic["difficulty_counts"].values()) == 2
    assert set(rep["frames"]["tickets"]["key"]) == {"J-0", "J-1", "J-2", "J-4"}
    assert rep["trend"][0]["month"] == "2025-12"
    assert rep["trend"][0]["tickets"]["in_list"] == 2  # J-0 + J-4 (not J-6 comment-only PR)


def test_report_supplement_key_without_ticket_record(tmp_path):
    github = {
        "prs": [{"source": "github", "repo": "o/r", "number": 1,
                 "title": "J-9 fix", "branch": "b", "author": "alice",
                 "state": "open", "created": "2026-01-05T00:00:00Z",
                 "merged_at": None}],
        "pr_comments": [],
    }
    rep = _report(tmp_path, months={"2026-01": []}, github=github)
    assert rep["month_keys"] == {"J-9"}
    assert rep["current"]["tickets"]["in_list"] == 1
    assert rep["current"]["tickets"]["completion_rate"] == 0.0
```

- [ ] **Step 2: Run tests, expect FAIL** (`month_keys` missing J-2 / in_list 1).

Run: `.venv/Scripts/python -m pytest tests/test_report.py::test_report_supplements_tickets_from_active_prs tests/test_report.py::test_report_supplement_key_without_ticket_record -v`

- [ ] **Step 3: Implement trong `metrics/report.py`**

- Thêm helper:
  `def _pr_ticket_keys_in_month(prs: pd.DataFrame, start, end) -> set[str]:`
  Trả `set()` nếu `prs.empty` hoặc thiếu cột `ticket_keys`; tính `created`/`merged_at` bằng `pd.to_datetime(..., utc=True)`; active mask = `created` trong `[start, end)` OR `merged_at` trong `[start, end)`; union các list `ticket_keys` (None → bỏ) của row active.
- Trong `build_team_report`: gọi `prs = attach_ticket_keys(prs, project_keys)` ngay sau scope PR (trước `months`/`month_keys`), bỏ lời gọi `attach_ticket_keys` cũ phía sau. Sau `month_keys = ticket_keys_by_month(...)`: với mỗi `ym` trong `months`, `s, e = _month_bounds(ym)`, `month_keys[ym] = month_keys.get(ym, set()) | _pr_ticket_keys_in_month(prs, s, e)`. `all_month_keys`, `metrics_for`, `month_tickets` và `report["month_keys"] = month_keys.get(year_month, set())` giữ nguyên (đã đọc dict mới).
- Cập nhật `README.md` + `CLAUDE.md`: phạm vi ticket tháng = key CSV tháng ∪ key gắn với PR `opened`/`merged` trong tháng; `fetch.py` tự bổ sung key từ PR active trong `--from..--to` và fetch ticket đó từ Backlog/Jira.

- [ ] **Step 4: Run full suite**

Run: `.venv/Scripts/python -m pytest -q` — Expected: PASS toàn bộ (sửa test cũ nếu fixture có PR key ngoài CSV làm đổi kỳ vọng, ghi rõ lý do).

- [ ] **Step 5: Commit**

```bash
git add metrics/report.py tests/test_report.py README.md CLAUDE.md docs/superpowers/specs/2026-12-27-pr-ticket-supplement-design.md docs/superpowers/plans/2026-12-27-pr-ticket-supplement.md
git commit -m "feat: count PR-referenced tickets in monthly report scope"
```
