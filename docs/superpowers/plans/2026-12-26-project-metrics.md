# Project Metrics Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Thu thập PR/comment từ Azure DevOps + GitHub và ticket/comment từ Backlog + Jira, phân loại comment bằng keyword local (Nhật/Anh), ước lượng độ khó ticket, join PR-ticket, rồi xuất báo cáo tháng theo team trong Jupyter.

**Architecture:** `fetch.py` (CLI, 4 connector REST) ghi JSON chuẩn hóa vào `data/raw/*.json`; `metrics/` chứa các hàm thuần (classify, join, difficulty, normalize, report) test được bằng pytest; `analysis.ipynb` chỉ là lớp hiển thị đọc raw JSON, gọi `metrics/report.py` rồi vẽ bảng/biểu đồ.

**Tech Stack:** Python 3.12, requests, python-dotenv, PyYAML, pandas, matplotlib, Jupyter, pytest.

**Spec:** `docs/superpowers/specs/2026-12-26-project-metrics-design.md`

## Global Constraints

- Không dùng LLM hay API ngoài cho phân loại/độ khó — chỉ keyword/rule local.
- Token chỉ trong `.env` (git-ignored); dữ liệu raw và processed chỉ trong `data/` (git-ignored).
- Không bảng/thống kê theo từng cá nhân, không xếp hạng giữa các team.
- Nhãn comment cố định: `blocker`, `major`, `minor`, `nit`, `question`, `praise`, `unclassified`; thứ tự ưu tiên đúng như liệt kê.
- Comment tiếng Nhật hoặc tiếng Anh; không hỗ trợ `AB#123`.
- GitHub là github.com. Mặc định khoảng thời gian: 1/1 năm hiện tại → hôm nay.
- Mọi thời gian lưu và so sánh ở UTC.

## Review Focus (những input dễ làm sai, có test riêng trong task tương ứng)

1. Bot comment (dependabot[bot], github-actions[bot]...) làm sai phân bố nhãn → lọc `is_bot` (Task 2).
2. Keyword tiếng Anh khớp giữa từ khác ("shows" chứa "how", "buggy" chứa "bug") → word-boundary cho keyword ASCII (Task 2).
3. Comment vừa praise vừa blocker ("LGTM but must fix X") → blocker thắng theo thứ tự ưu tiên (Task 2).
4. PR có nhiều mã ticket, mã viết thường trên tên nhánh (`proj-12-fix`) → tách hết, chuẩn hóa hoa (Task 3).
5. Timestamp lẫn timezone (Jira `+0900`, Azure `Z`, GitHub `Z`) → quy hết về UTC khi normalize (Task 5).

---

### Task 1: Scaffold + config

**Files:**
- Create: `requirements.txt`, `.gitignore`, `.env.example`, `teams.yml`, `metrics/__init__.py`, `metrics/config.py`, `tests/__init__.py`, `tests/test_config.py`

**Interfaces:**
- Produces:
  - `load_teams(path="teams.yml") -> dict[str, dict]` — map team name → team config.
  - `load_ticket_keys(team: str, year_month: str, teams_dir="teams") -> set[str]` — đọc `teams/<team>/tickets-<YYYY-MM>.csv` cột `key`, strip, bỏ dòng trống, trả về tập mã in hoa; file không có → `FileNotFoundError`.
  - `unique_sources(teams: dict) -> dict` — keys `azure_repos`, `github_repos`, `backlog_projects`, `jira_projects`; list sorted, dedup.
  - `team_size(team_cfg: dict) -> int` — `len(team_cfg["members"])`.
  - `months_between(start: datetime.date, end: datetime.date) -> list[str]` — mọi `YYYY-MM` có giao với `[start, end]`, tăng dần.

- [ ] **Step 1: Tạo venv và cài deps**

`requirements.txt`:
```
requests
python-dotenv
pyyaml
pandas
matplotlib
jupyter
pytest
```
Chạy: `python -m venv .venv && .venv/Scripts/python -m pip install -r requirements.txt`

`.gitignore`:
```
.env
data/
.venv/
__pycache__/
.ipynb_checkpoints/
```

`.env.example` (ghi đủ 8 biến, giá trị để trống):
```
AZURE_ORG=
AZURE_PROJECT=
AZURE_PAT=
GITHUB_TOKEN=
BACKLOG_SPACE=
BACKLOG_API_KEY=
JIRA_BASE_URL=
JIRA_EMAIL=
JIRA_API_TOKEN=
JIRA_STORY_POINTS_FIELD=
```
(9 biến; `JIRA_STORY_POINTS_FIELD` có thể trống.)

`teams.yml` mẫu tối thiểu (comment hướng dẫn, một team ví dụ):
```yaml
teams:
  example-team:
    members:
      - name: alice
        github: alice
        azure: alice@example.com
        backlog: alice
        jira: alice@example.com
    azure:
      repos: [example-repo]
    github:
      repos: [example-org/example-repo]
    backlog:
      projects: [EX]
    jira:
      projects: [EXJ]
```

- [ ] **Step 2: Viết test config** `tests/test_config.py`

```python
import datetime as dt
from pathlib import Path

from metrics.config import load_teams, load_ticket_keys, months_between, team_size, unique_sources


def test_load_teams_and_unique_sources(tmp_path):
    (tmp_path / "teams.yml").write_text(
        "teams:\n"
        "  a:\n"
        "    members: [{name: x}, {name: y}]\n"
        "    azure: {repos: [r1]}\n"
        "    github: {repos: [o/r1]}\n"
        "    backlog: {projects: [P]}\n"
        "    jira: {projects: [J]}\n"
        "  b:\n"
        "    members: [{name: z}]\n"
        "    azure: {repos: [r1, r2]}\n"
        "    github: {repos: [o/r1]}\n"
        "    backlog: {projects: [P, Q]}\n"
        "    jira: {projects: [J]}\n",
        encoding="utf-8",
    )
    teams = load_teams(tmp_path / "teams.yml")
    assert team_size(teams["a"]) == 2
    assert unique_sources(teams) == {
        "azure_repos": ["r1", "r2"],
        "github_repos": ["o/r1"],
        "backlog_projects": ["P", "Q"],
        "jira_projects": ["J"],
    }


def test_load_ticket_keys_from_csv(tmp_path):
    d = tmp_path / "teams" / "a"
    d.mkdir(parents=True)
    (d / "tickets-2026-01.csv").write_text("key\nproj-12\n\nABC-5\n", encoding="utf-8")
    assert load_ticket_keys("a", "2026-01", teams_dir=tmp_path / "teams") == {"PROJ-12", "ABC-5"}


def test_months_between():
    assert months_between(dt.date(2025, 11, 15), dt.date(2026, 2, 3)) == [
        "2025-11", "2025-12", "2026-01", "2026-02",
    ]
```

- [ ] **Step 3: Chạy test để thấy fail**

Run: `.venv/Scripts/python -m pytest tests/test_config.py -v`
Expected: FAIL `ModuleNotFoundError: No module named 'metrics.config'`

- [ ] **Step 4: Viết `metrics/config.py` và `metrics/__init__.py` (file rỗng)**

`load_teams` dùng `yaml.safe_load` trả `data["teams"]`. `load_ticket_keys` dùng `csv.DictReader`, chuẩn hóa `key.strip().upper()`. `months_between` sinh từng tháng từ `start.year/month` đến `end.year/month`. `unique_sources` lấy `team.get(kind, {}).get("repos" or "projects", [])`.

- [ ] **Step 5: Chạy test pass**

Run: `.venv/Scripts/python -m pytest tests/test_config.py -v` → Expected: 3 passed.

- [ ] **Step 6: Commit**

```bash
git add requirements.txt .gitignore .env.example teams.yml metrics/ tests/
git commit -m "feat: scaffold project and team config loader"
```

---

### Task 2: Phân loại comment

**Files:**
- Create: `metrics/classify.py`, `tests/test_classify.py`

**Interfaces:**
- Produces:
  - `LABELS: list[str]` — 7 nhãn theo thứ tự ưu tiên.
  - `KEYWORDS: dict[str, list[str]]` — nhãn → keyword Nhật + Anh (bảng sửa được).
  - `BOT_NAMES: set[str]` — tên bot lowercase.
  - `is_bot(author: str) -> bool` — true nếu `author.lower()` trong `BOT_NAMES` hoặc kết thúc bằng `[bot]`.
  - `classify_comment(body: str) -> str | None` — `None` nếu rỗng/không có ký tự chữ-số (`\w`); ngược lại nhãn đầu tiên trong `KEYWORDS` khớp, không khớp → `"unclassified"`.
  - `label_comments(df: pd.DataFrame) -> pd.DataFrame` — input có cột `author`, `body`; bỏ dòng bot và dòng `classify_comment` trả `None`; thêm cột `label`; giữ nguyên các cột khác.

**Quy tắc khớp:** keyword toàn ký tự ASCII chữ-số/khoảng trắng → so khớp không phân biệt hoa thường theo word boundary (`\b...\b`); keyword có ký tự không phải chữ-số ASCII (vd `?`, `？`) hoặc có ký tự Nhật → so khớp substring trên chuỗi đã lowercase.

Từ điển khởi đầu:
- blocker: `blocker`, `blocking`, `must fix`, `cannot merge`, `can't merge`, `do not merge`, `ブロッカー`, `必須`, `致命的`, `マージできない`
- major: `bug`, `broken`, `crash`, `security`, `incorrect`, `wrong`, `critical`, `バグ`, `不具合`, `誤り`, `間違い`, `重大`, `要修正`
- minor: `minor`, `suggestion`, `improvement`, `could we`, `could you`, `nice to have`, `軽微`, `改善`, `提案`, `できれば`
- nit: `nit`, `nitpick`, `typo`, `naming`, `formatting`, `style`, `些細`, `タイポ`, `誤字`, `表記`, `スタイル`
- question: `?`, `？`, `why`, `how`, `clarify`, `なぜ`, `どうして`, `確認`, `質問`
- praise: `lgtm`, `looks good`, `nice`, `thanks`, `great`, `ありがとう`, `素晴らしい`, `いいね`

- [ ] **Step 1: Viết test** `tests/test_classify.py`

```python
import pandas as pd

from metrics.classify import classify_comment, is_bot, label_comments


def test_each_label_japanese_and_english():
    assert classify_comment("This is a blocker, cannot merge") == "blocker"
    assert classify_comment("ここは必須です。修正してください") == "blocker"
    assert classify_comment("There is a bug in this branch") == "major"
    assert classify_comment("バグがあります") == "major"
    assert classify_comment("Minor suggestion: rename") == "minor"
    assert classify_comment("軽微な改善提案です") == "minor"
    assert classify_comment("nit: typo here") == "nit"
    assert classify_comment("誤字があります") == "nit"
    assert classify_comment("Why did you change this?") == "question"
    assert classify_comment("なぜこうしたのですか") == "question"
    assert classify_comment("LGTM") == "praise"
    assert classify_comment("ありがとうございます") == "praise"


def test_ascii_keywords_use_word_boundary():
    assert classify_comment("This shows the diff clearly") == "unclassified"


def test_priority_blocker_beats_praise():
    assert classify_comment("LGTM but must fix the nil check") == "blocker"


def test_empty_or_emoji_only_returns_none():
    assert classify_comment("   ") is None
    assert classify_comment("👍") is None


def test_bot_detection_and_filter():
    assert is_bot("dependabot[bot]")
    assert is_bot("github-actions[bot]")
    assert not is_bot("alice")
    df = pd.DataFrame({
        "author": ["alice", "dependabot[bot]", "bob"],
        "body": ["must fix", "bug", "LGTM"],
    })
    out = label_comments(df)
    assert list(out["label"]) == ["blocker", "praise"]
    assert "dependabot[bot]" not in set(out["author"])
```

- [ ] **Step 2: Chạy test fail**

Run: `.venv/Scripts/python -m pytest tests/test_classify.py -v` → Expected: FAIL import error.

- [ ] **Step 3: Viết `metrics/classify.py`** với bảng keyword trên, `BOT_NAMES` gồm ít nhất `dependabot[bot]`, `dependabot`, `github-actions[bot]`, `azure-pipelines[bot]`, `codecov[bot]`, `renovate[bot]`, `sonarcloud[bot]`, `stale[bot]`. `label_comments` dùng `.apply` cho từng dòng.

- [ ] **Step 4: Chạy test pass**

Run: `.venv/Scripts/python -m pytest tests/test_classify.py -v` → Expected: 5 passed.

- [ ] **Step 5: Commit**

```bash
git add metrics/classify.py tests/test_classify.py
git commit -m "feat: add keyword-based comment classifier"
```

---

### Task 3: Join PR ↔ ticket

**Files:**
- Create: `metrics/join.py`, `tests/test_join.py`

**Interfaces:**
- Consumes: không (chỉ pandas).
- Produces:
  - `extract_ticket_keys(text: str, project_keys: Iterable[str]) -> set[str]` — regex `\b(?:<keys>)-(?:#)?\d+\b` (không phân biệt hoa thường trên prefix), trả tập mã in hoa. Hỗ trợ dạng `AB#123`? Không — chỉ `PREFIX-N`.
  - `attach_ticket_keys(prs: pd.DataFrame, project_keys: Iterable[str]) -> pd.DataFrame` — thêm cột `ticket_keys` (list sorted, rỗng nếu không có), tách từ `title`, `description`, `branch`; cột thiếu/`None` coi như chuỗi rỗng.
  - `link_prs_to_tickets(prs: pd.DataFrame, tickets: pd.DataFrame) -> pd.DataFrame` — explode `ticket_keys`, chỉ giữ mã có trong `tickets["key"]`; cột trả về `ticket_key`, `pr_source`, `repo`, `number`.

- [ ] **Step 1: Viết test** `tests/test_join.py`

```python
import pandas as pd

from metrics.join import attach_ticket_keys, extract_ticket_keys, link_prs_to_tickets


def test_extract_from_various_texts():
    keys = ["PROJ", "ABC"]
    assert extract_ticket_keys("Fix login (PROJ-12)", keys) == {"PROJ-12"}
    assert extract_ticket_keys("proj-5-fix-branch", keys) == {"PROJ-5"}
    assert extract_ticket_keys("PROJ-1 and ABC-2 and PROJ-1", keys) == {"PROJ-1", "ABC-2"}
    assert extract_ticket_keys("XYZ-9 belongs to other team", keys) == set()
    assert extract_ticket_keys(None, keys) == set()


def test_attach_merges_title_description_branch():
    prs = pd.DataFrame([{
        "title": "PROJ-12 fix", "description": "See ABC-7", "branch": "proj-3-work",
    }])
    out = attach_ticket_keys(prs, ["PROJ", "ABC"])
    assert out.loc[0, "ticket_keys"] == ["ABC-7", "PROJ-12", "PROJ-3"]


def test_link_only_matching_tickets():
    prs = pd.DataFrame([
        {"source": "github", "repo": "o/r", "number": 1, "ticket_keys": ["PROJ-1", "OTHER-9"]},
        {"source": "github", "repo": "o/r", "number": 2, "ticket_keys": []},
    ])
    tickets = pd.DataFrame([{"key": "PROJ-1"}])
    links = link_prs_to_tickets(prs, tickets)
    assert list(links.columns) == ["ticket_key", "pr_source", "repo", "number"]
    assert links.to_dict("records") == [
        {"ticket_key": "PROJ-1", "pr_source": "github", "repo": "o/r", "number": 1}
    ]
```

- [ ] **Step 2: Chạy test fail**

Run: `.venv/Scripts/python -m pytest tests/test_join.py -v` → Expected: FAIL import error.

- [ ] **Step 3: Viết `metrics/join.py`**

Regex: `re.compile(r"(?<![A-Za-z0-9])(" + "|".join(re.escape(k) for k in sorted(project_keys)) + r")-(\d+)", re.IGNORECASE)`; `finditer`, trả `f"{m.group(1).upper()}-{m.group(2)}"`. `project_keys` rỗng → trả `set()`.

- [ ] **Step 4: Chạy test pass**

Run: `.venv/Scripts/python -m pytest tests/test_join.py -v` → Expected: 3 passed.

- [ ] **Step 5: Commit**

```bash
git add metrics/join.py tests/test_join.py
git commit -m "feat: extract ticket keys from PRs and link to tickets"
```

---

### Task 4: Độ khó ticket

**Files:**
- Create: `metrics/difficulty.py`, `tests/test_difficulty.py`

**Interfaces:**
- Consumes: `links` từ `metrics.join.link_prs_to_tickets`.
- Produces:
  - `score_ticket(points: float | None, comment_count: int, changed_lines: int, changed_files: int, open_days: float) -> dict` — trả dict gồm `diff_points` (=points hoặc 0), `diff_comments` (=0.5×comment_count), `diff_lines` (=changed_lines/100), `diff_files` (=changed_files/10), `diff_days` (=open_days/7), `difficulty_score` (=tổng 5 thành phần, làm tròn 6 chữ số sau dấu phẩy; các thành phần giữ nguyên không làm tròn).
  - `level_for(score: float, low: float = 3.0, high: float = 8.0) -> str` — `< low` → `"low"`, `< high` → `"medium"`, còn lại `"high"`.
  - `compute_difficulty(tickets: pd.DataFrame, ticket_comments: pd.DataFrame, links: pd.DataFrame, prs: pd.DataFrame) -> pd.DataFrame` — trả `tickets` copy thêm các cột `diff_comments`, `diff_lines`, `diff_files`, `diff_days`, `difficulty_score`, `difficulty_level`. Comment đếm theo `ticket_key`; PR liên quan join `links` với `prs` theo `(pr_source == source, repo, number)`, cộng `additions + deletions` (NaN=0) và `files_changed` (NaN=0); `points` lấy từ cột `points`; `open_days` = (`closed` nếu có else `updated`) − `created`, đơn vị ngày, âm/NaN → 0. Không ghi đè cột `diff_points`.

- [ ] **Step 1: Viết test** `tests/test_difficulty.py`

```python
import pandas as pd

from metrics.difficulty import compute_difficulty, level_for, score_ticket


def test_score_components():
    s = score_ticket(5, 2, 300, 10, 7)
    assert s["diff_points"] == 5
    assert s["diff_comments"] == 1.0
    assert s["diff_lines"] == 3.0
    assert s["diff_files"] == 1.0
    assert s["diff_days"] == 1.0
    assert s["difficulty_score"] == 11.0
    assert score_ticket(None, 0, 0, 0, 0)["difficulty_score"] == 0.0


def test_levels():
    assert level_for(2.9) == "low"
    assert level_for(3.0) == "medium"
    assert level_for(8.0) == "high"


def test_compute_difficulty_aggregates_comments_and_prs():
    tickets = pd.DataFrame([{
        "key": "PROJ-1", "points": 3,
        "created": pd.Timestamp("2026-01-01", tz="UTC"),
        "updated": pd.Timestamp("2026-01-05", tz="UTC"),
        "closed": pd.NaT,
    }])
    comments = pd.DataFrame([{"ticket_key": "PROJ-1"}, {"ticket_key": "PROJ-1"}])
    links = pd.DataFrame([
        {"ticket_key": "PROJ-1", "pr_source": "github", "repo": "o/r", "number": 1},
        {"ticket_key": "PROJ-1", "pr_source": "github", "repo": "o/r", "number": 2},
    ])
    prs = pd.DataFrame([
        {"source": "github", "repo": "o/r", "number": 1,
         "additions": 40, "deletions": 60, "files_changed": 5},
        {"source": "github", "repo": "o/r", "number": 2,
         "additions": 10, "deletions": 0, "files_changed": 1},
    ])
    out = compute_difficulty(tickets, comments, links, prs).iloc[0]
    assert out["diff_comments"] == 1.0
    assert out["diff_lines"] == 1.1
    assert out["diff_files"] == 0.6
    assert out["diff_days"] == 4 / 7
    assert out["difficulty_score"] == round(3 + 1.0 + 1.1 + 0.6 + 4 / 7, 6)
    assert out["difficulty_level"] == "medium"
```

- [ ] **Step 2: Chạy test fail** → `.venv/Scripts/python -m pytest tests/test_difficulty.py -v`, Expected: import error.

- [ ] **Step 3: Viết `metrics/difficulty.py`** theo công thức trong Interfaces. Timestamps phải là UTC (normalize đảm bảo).

- [ ] **Step 4: Chạy test pass** → Expected: 3 passed.

- [ ] **Step 5: Commit**

```bash
git add metrics/difficulty.py tests/test_difficulty.py
git commit -m "feat: add heuristic ticket difficulty scoring"
```

---

### Task 5: Chuẩn hóa raw JSON thành DataFrame

**Files:**
- Create: `metrics/normalize.py`, `tests/test_normalize.py`

**Interfaces:**
- Produces:
  - Hằng cột: `PR_COLUMNS`, `PR_COMMENT_COLUMNS`, `TICKET_COLUMNS`, `TICKET_COMMENT_COLUMNS` (đúng schema trong spec).
  - Raw file layout `data/raw/<source>.json`: nguồn PR (`azure`, `github`) = `{"prs": [...], "pr_comments": [...]}`; nguồn ticket (`backlog`, `jira`) = `{"tickets": [...], "ticket_comments": [...]}`. Trường thiếu tự điền `None`.
  - `load_all(data_dir="data/raw") -> dict[str, pd.DataFrame]` — keys `prs`, `pr_comments`, `tickets`, `ticket_comments`; đọc các file có mặt trong `[azure, github, backlog, jira]`; concat; ngày tháng (`created`, `updated`, `closed`, `merged_at`, `closed_at`) parse về UTC (`pd.to_datetime(..., utc=True, errors="coerce")`); không có dữ liệu → DataFrame rỗng đúng cột.
- Cột:
  - `PR_COLUMNS`: `source, repo, number, title, description, branch, author, state, created, merged_at, closed_at, reviewers, files_changed, additions, deletions, commits_count`
  - `PR_COMMENT_COLUMNS`: `source, repo, pr_number, kind, author, created, file_path, body`
  - `TICKET_COLUMNS`: `source, key, project, title, status, status_category, type, priority, points, created, updated, closed, assignee, reporter, labels`
  - `TICKET_COMMENT_COLUMNS`: `source, ticket_key, author, created, body`

- [ ] **Step 1: Viết test** `tests/test_normalize.py`

```python
import json

import pandas as pd

from metrics.normalize import load_all


def test_loads_and_parses_utc(tmp_path):
    (tmp_path / "github.json").write_text(json.dumps({
        "prs": [{"source": "github", "repo": "o/r", "number": 1, "created": "2026-01-02T03:04:05Z"}],
        "pr_comments": [],
    }), encoding="utf-8")
    (tmp_path / "jira.json").write_text(json.dumps({
        "tickets": [{
            "source": "jira", "key": "J-1",
            "created": "2026-01-02T12:04:05.000+0900",
        }],
        "ticket_comments": [],
    }), encoding="utf-8")
    data = load_all(tmp_path)
    assert data["prs"].loc[0, "created"] == pd.Timestamp("2026-01-02 03:04:05", tz="UTC")
    assert data["tickets"].loc[0, "created"] == pd.Timestamp("2026-01-02 03:04:05", tz="UTC")
    assert "description" in data["prs"].columns
    assert data["pr_comments"].empty and "file_path" in data["pr_comments"].columns


def test_missing_files_give_empty_frames(tmp_path):
    data = load_all(tmp_path)
    assert set(data) == {"prs", "pr_comments", "tickets", "ticket_comments"}
    assert data["prs"].empty and "merged_at" in data["prs"].columns
```

- [ ] **Step 2: Chạy test fail** → `.venv/Scripts/python -m pytest tests/test_normalize.py -v`, Expected: import error.

- [ ] **Step 3: Viết `metrics/normalize.py`** với `pd.DataFrame(rows, columns=...)` cho từng nguồn rồi concat, parse date theo cột tương ứng.

- [ ] **Step 4: Chạy test pass** → Expected: 2 passed.

- [ ] **Step 5: Commit**

```bash
git add metrics/normalize.py tests/test_normalize.py
git commit -m "feat: normalize raw source JSON to dataframes"
```

---

### Task 6: `fetch.py` — 4 connector + CLI

**Files:**
- Create: `fetch.py`, `tests/test_fetch.py`

**Interfaces:**
- Consumes: `metrics.config.load_teams`, `unique_sources`, `load_ticket_keys`, `months_between`.
- Produces (trong `fetch.py`):
  - `map_github_pr(raw: dict, repo: str, detail: dict | None = None) -> dict` — `detail` là response chi tiết PR (nếu thiếu thì các trường thống kê để `None`), `map_github_comment(raw: dict, repo: str, pr_number: int, kind: str) -> dict`
  - `map_azure_pr(raw: dict, repo: str) -> dict`, `map_azure_comment(raw: dict, repo: str, pr_number: int) -> dict`
  - `map_backlog_issue(raw: dict, project: str) -> dict`, `map_backlog_comment(raw: dict, issue_key: str) -> dict`
  - `map_jira_issue(raw: dict, story_points_field: str | None) -> dict`, `map_jira_comment(raw: dict, issue_key: str) -> dict`
  - `request_json(session, url, *, headers=None, params=None, retries=3, backoff=2.0) -> dict` — retry khi status 429/5xx, `time.sleep(backoff * (attempt+1))`, lỗi khác raise `for status >= 400`.
  - `fetch_github(repos, since, until, token) -> dict`, `fetch_azure(repos, since, until) -> dict`, `fetch_backlog(projects, keys, since, until) -> dict`, `fetch_jira(projects, keys, since, until) -> dict`.
  - `main(argv=None)` — flags `--from`, `--to`, `--sources` (mặc định `azure,github,backlog,jira`), `--out` (mặc định `data/raw`); mặc định `--from` = 1/1 năm hiện tại, `--to` = hôm nay. Đọc `.env` bằng `dotenv.load_dotenv()`. Ghi `<out>/<source>.json`, in số bản ghi mỗi nguồn.

Mapping chuẩn:
- GitHub PR: `id→number`, `head.ref→branch`, `user.login→author`, `state→state`, `created_at/merged_at/closed_at`, `requested_reviewers[].login→reviewers` (list), `files_changed` từ detail call `GET /pulls/{n}` (`changed_files`, `additions`, `deletions`, `commits`), description = `body`.
- Azure PR: `pullRequestId→number`, `sourceRefName` bỏ tiền tố `refs/heads/` → branch, `createdBy.uniqueName→author`, `status` (`completed`→merged, `abandoned`→closed, else open), `creationDate→created`, `closedDate→closed_at`, `merged_at` = `closedDate` khi state=`completed` else None, `title`, `description`, `reviewers[].uniqueName→reviewers`. `files_changed/additions/deletions/commits_count` để `None`.
- Backlog issue: `issueKey→key`, `projectId`→ project key tra từ map project id→key khi fetch, `summary→title`, `status.name→status`, `status_category` = `"done"` nếu `status.id` nằm trong nhóm `4` (Resolved/Closed của Backlog) else `"open"`, `issueType.name→type`, `priority.name→priority`, `estimatedHours→points`, `created/updated`, `closed` = `updated` nếu done else None, `assignee.name`, `createdUser.name→reporter`, `category[].name→labels`.
- Jira issue: `key`, `fields.project.key→project`, `fields.summary→title`, `fields.status.name→status`, `fields.status.statusCategory.key == "done"` → `status_category`, `fields.issuetype.name→type`, `fields.priority.name→priority`, `fields[story_points_field]→points`, `fields.created/updated`, `fields.resolutiondate→closed`, `fields.assignee.displayName`, `fields.reporter.displayName`, `fields.labels→labels`.
- Comment chung: tác giả lấy từ field tác giả của từng nguồn (`user.login`, `author.uniqueName`, `createdUser.name`, `author.displayName`); body (`body`, `content`, `renderedBody`? dùng `content`), `created`.
- Jira search: `GET {JIRA_BASE_URL}/rest/api/3/search?jql=project in (...) AND updated >= "YYYY-MM-DD"&startAt=...&maxResults=100&fields=*all`; lấy ticket theo CSV key bằng `GET /rest/api/3/issue/{key}`; comment `GET /rest/api/3/issue/{key}/comment`.
- Backlog: resolve project key→id bằng `GET /api/v2/projects/{key}?apiKey=...`; `GET /api/v2/issues?apiKey=...&projectId[]=ID&updatedSince=YYYY-MM-DD&count=100&offset=...`; ticket CSV key bằng `GET /api/v2/issues/{key}?apiKey=...`; comment `GET /api/v2/issues/{key}/comments?apiKey=...&count=100&offset=...`.
- Azure: base `https://dev.azure.com/{AZURE_ORG}/{AZURE_PROJECT}/_apis/git/repositories/{repo}` với auth Basic `("", AZURE_PAT)`; PR list `GET .../pullrequests?api-version=7.1&searchCriteria.status=all&$top=100&$skip=...` lọc client-side `closed_at or updated >= since` (giữ PR còn mở); comment `GET .../pullrequests/{id}/threads?api-version=7.1`, mỗi comment có `content` không rỗng thành một record `kind="review_comment"`, `file_path` từ `threadContext.filePath`.
- GitHub: headers `Authorization: Bearer {token}`, `Accept: application/vnd.github+json`; PR list `GET https://api.github.com/repos/{repo}/pulls?state=all&sort=updated&direction=desc&per_page=100&page=n`, dừng khi hết trang hoặc item `updated_at < since`; review comments `/pulls/{n}/comments` (`kind="review_comment"`, `path→file_path`), reviews `/pulls/{n}/reviews` (`kind="review_summary"`, body rỗng vẫn giữ — classifier bỏ sau), issue comments `/issues/{n}/comments` (`kind="issue_comment"`).

- [ ] **Step 1: Viết test mapper** `tests/test_fetch.py`

```python
import fetch


def test_map_github_pr():
    raw = {
        "number": 7, "title": "PROJ-1 fix", "body": "desc",
        "head": {"ref": "proj-1-fix"}, "user": {"login": "alice"},
        "state": "closed", "created_at": "2026-01-02T00:00:00Z",
        "merged_at": "2026-01-03T00:00:00Z", "closed_at": "2026-01-03T00:00:00Z",
        "requested_reviewers": [{"login": "bob"}],
    }
    detail = {"changed_files": 4, "additions": 30, "deletions": 10, "commits": 2}
    out = fetch.map_github_pr(raw, "o/r", detail=detail)
    assert out["number"] == 7 and out["branch"] == "proj-1-fix"
    assert out["reviewers"] == ["bob"]
    assert out["files_changed"] == 4 and out["additions"] == 30
    assert out["deletions"] == 10 and out["commits_count"] == 2


def test_map_azure_pr():
    raw = {
        "pullRequestId": 12, "title": "J-2", "description": "d",
        "sourceRefName": "refs/heads/j-2-work", "createdBy": {"uniqueName": "alice@x"},
        "status": "completed", "creationDate": "2026-01-02T00:00:00Z",
        "closedDate": "2026-01-04T00:00:00Z",
        "reviewers": [{"uniqueName": "bob@x"}],
    }
    out = fetch.map_azure_pr(raw, "repo1")
    assert out["number"] == 12 and out["branch"] == "j-2-work"
    assert out["state"] == "merged" and out["merged_at"] == "2026-01-04T00:00:00Z"
    assert out["reviewers"] == ["bob@x"]


def test_map_jira_issue_and_comment():
    raw = {
        "key": "J-2",
        "fields": {
            "project": {"key": "J"}, "summary": "s",
            "status": {"name": "Done", "statusCategory": {"key": "done"}},
            "issuetype": {"name": "Story"}, "priority": {"name": "High"},
            "customfield_10016": 5,
            "created": "2026-01-01T00:00:00.000+0900",
            "updated": "2026-01-02T00:00:00.000+0900",
            "resolutiondate": "2026-01-02T00:00:00.000+0900",
            "assignee": {"displayName": "Alice"}, "reporter": {"displayName": "Bob"},
            "labels": ["a"],
        },
    }
    out = fetch.map_jira_issue(raw, "customfield_10016")
    assert out["points"] == 5 and out["status_category"] == "done"
    assert out["type"] == "Story" and out["labels"] == ["a"]
    c = fetch.map_jira_comment(
        {"author": {"displayName": "Alice"}, "created": "2026-01-01T00:00:00.000+0900",
         "body": "must fix"}, "J-2",
    )
    assert c["ticket_key"] == "J-2" and c["author"] == "Alice"


def test_map_backlog_issue():
    raw = {
        "issueKey": "EX-3", "summary": "s", "estimatedHours": 4,
        "status": {"id": 4, "name": "Closed"},
        "issueType": {"name": "Bug"}, "priority": {"name": "High"},
        "created": "2026-01-01T00:00:00Z", "updated": "2026-01-02T00:00:00Z",
        "assignee": {"name": "Alice"}, "createdUser": {"name": "Bob"},
        "category": [{"name": "c1"}],
    }
    out = fetch.map_backlog_issue(raw, "EX")
    assert out["key"] == "EX-3" and out["points"] == 4
    assert out["status_category"] == "done" and out["closed"] == "2026-01-02T00:00:00Z"
```

- [ ] **Step 2: Chạy test fail** → `.venv/Scripts/python -m pytest tests/test_fetch.py -v`, Expected: import/attribute error.

- [ ] **Step 3: Viết `fetch.py`** với các mapper, `request_json`, `fetch_*`, `main`. Mỗi `fetch_*` thu thập key CSV truyền vào từ `main` (đọc qua `load_ticket_keys` cho mọi team và mọi tháng trong khoảng, gộp set, truyền cho `fetch_backlog`/`fetch_jira`; PR nguồn từ `unique_sources(teams)`). Lỗi mạng đã retry trong `request_json`.

- [ ] **Step 4: Chạy test pass** → Expected: 4 passed. Thêm kiểm tra CLI khô: `.venv/Scripts/python fetch.py --help` in usage.

- [ ] **Step 5: Commit**

```bash
git add fetch.py tests/test_fetch.py
git commit -m "feat: add REST connectors and fetch CLI for 4 sources"
```

---

### Task 7: Tổng hợp báo cáo

**Files:**
- Create: `metrics/report.py`, `tests/test_report.py`

**Interfaces:**
- Consumes: `metrics.config.*`, `metrics.normalize.load_all`, `metrics.classify.label_comments`, `metrics.join.*`, `metrics.difficulty.compute_difficulty`.
- Produces:
  - `month_bounds(year_month: str) -> tuple[pd.Timestamp, pd.Timestamp]` — `YYYY-MM-01 00:00 UTC` inclusive đến tháng sau exclusive.
  - `pr_metrics(prs, pr_comments, start, end, member_count) -> dict`: `opened`, `merged`, `median_merge_hours` (created→merged_at, PR merge trong khoảng), `median_first_review_hours` (PR mở trong khoảng, thời gian tới comment/review đầu tiên), `median_comments_per_pr` (PR mở trong khoảng), `median_pr_size` (`additions + deletions`, NaN bỏ qua), `prs_with_ticket_ratio` (PR mở trong khoảng có `ticket_keys` không rỗng), `merged_per_member` (`merged / member_count`, member_count 0 → None).
  - `comment_metrics(pr_comments_labeled, ticket_comments_labeled, start, end) -> dict`: `counts` (7 nhãn, thiếu = 0), `total`, `blocker_major_ratio`, `unclassified_ratio`. Chỉ tính comment có `created` trong `[start, end)`.
  - `ticket_metrics(tickets, ticket_comments_labeled, links, prs, monthly_keys, start, end, open_long_days=30) -> dict`: `in_list` (len `monthly_keys`), `closed_in_month` (ticket trong `monthly_keys`, `status_category == "done"`, `closed` trong khoảng), `completion_rate` (`closed_in_month / in_list`, in_list=0 → None), `median_lead_days` (closed trong khoảng toàn bộ, `closed - created` ngày), `open_too_long` (ticket `status_category != "done"` và `now`-like = `end`, `end - created > open_long_days`), `difficulty_counts` (từ tickets đã `compute_difficulty`, đếm `low/medium/high`), `tickets_with_blocker_ratio` (trong `links` của ticket thuộc tháng, tỷ lệ ticket có comment PR hoặc ticket nhãn `blocker`/`major`), `median_prs_per_ticket`.
  - `build_team_report(team, year_month, data_dir="data/raw", teams_path="teams.yml", teams_dir="teams", prev_months=5) -> dict`: lọc dữ liệu theo team (PR: `source`+`repo` nằm trong repo team; ticket: `source`+`project` thuộc team hoặc key trong danh sách tháng), gán nhãn comment, tính difficulty, trả `{"team": team, "month": year_month, "current": {...3 metrics dicts...}, "trend": [{"month": m, "pr": ..., "comments": ..., "tickets": ...}, ...], "retro": [str, ...]}`.
  - `retro_points(current: dict, prev: dict | None) -> list[str]`: sinh dòng tiếng Việt cho các điều kiện — `completion_rate < 0.8` → "Tỷ lệ hoàn thành ticket trong tháng dưới 80%."; so `prev` (nếu có): `blocker_major_ratio` tăng ≥ 0.05 → "Tỷ lệ comment blocker/major tăng so với tháng trước."; `median_merge_hours` tăng ≥ 20% → "Thời gian merge PR trung vị tăng so với tháng trước."; `unclassified_ratio > 0.3` → "Nhiều comment chưa phân loại (>30%) — nên bổ sung từ khóa." Giới hạn heuristic ghi ở notebook.

- [ ] **Step 1: Viết test** `tests/test_report.py`

```python
import pandas as pd

from metrics.report import comment_metrics, month_bounds, pr_metrics, retro_points, ticket_metrics


def ts(s):
    return pd.Timestamp(s, tz="UTC")


def test_month_bounds():
    s, e = month_bounds("2026-01")
    assert s == ts("2026-01-01") and e == ts("2026-02-01")


def test_pr_metrics_basic():
    prs = pd.DataFrame([
        {"source": "github", "repo": "o/r", "number": 1,
         "created": ts("2026-01-02"), "merged_at": ts("2026-01-02 12:00"),
         "additions": 10, "deletions": 20, "ticket_keys": ["P-1"]},
        {"source": "github", "repo": "o/r", "number": 2,
         "created": ts("2026-01-05"), "merged_at": pd.NaT,
         "additions": 30, "deletions": 40, "ticket_keys": []},
    ])
    comments = pd.DataFrame([
        {"repo": "o/r", "pr_number": 1, "created": ts("2026-01-02 02:00")},
    ])
    m = pr_metrics(prs, comments, ts("2026-01-01"), ts("2026-02-01"), member_count=2)
    assert m["opened"] == 2 and m["merged"] == 1
    assert m["median_merge_hours"] == 12.0
    assert m["median_first_review_hours"] == 2.0
    assert m["median_pr_size"] == 50
    assert m["prs_with_ticket_ratio"] == 0.5
    assert m["merged_per_member"] == 0.5


def test_comment_metrics_labels_and_priority():
    pr_c = pd.DataFrame([
        {"created": ts("2026-01-03"), "label": "blocker"},
        {"created": ts("2026-01-04"), "label": "nit"},
        {"created": ts("2026-02-01"), "label": "major"},
    ])
    t_c = pd.DataFrame([
        {"created": ts("2026-01-05"), "label": "unclassified"},
    ])
    m = comment_metrics(pr_c, t_c, ts("2026-01-01"), ts("2026-02-01"))
    assert m["counts"]["blocker"] == 1 and m["counts"]["praise"] == 0
    assert m["total"] == 3
    assert m["blocker_major_ratio"] == round(1 / 3, 4)
    assert m["unclassified_ratio"] == round(1 / 3, 4)


def test_ticket_metrics_completion_and_open_long():
    tickets = pd.DataFrame([
        {"source": "jira", "key": "J-1", "status_category": "done",
         "created": ts("2026-01-01"), "updated": ts("2026-01-03"),
         "closed": ts("2026-01-03"), "difficulty_level": "high"},
        {"source": "jira", "key": "J-2", "status_category": "open",
         "created": ts("2025-12-01"), "updated": ts("2026-01-02"),
         "closed": pd.NaT, "difficulty_level": "low"},
    ])
    links = pd.DataFrame(columns=["ticket_key", "pr_source", "repo", "number"])
    tc = pd.DataFrame(columns=["ticket_key", "created", "author", "body", "label"])
    m = ticket_metrics(tickets, tc, links, pd.DataFrame(), {"J-1", "J-2"},
                       ts("2026-01-01"), ts("2026-02-01"))
    assert m["in_list"] == 2 and m["closed_in_month"] == 1
    assert m["completion_rate"] == 0.5
    assert m["median_lead_days"] == 2.0
    assert m["open_too_long"] == 1
    assert m["difficulty_counts"] == {"low": 1, "medium": 0, "high": 1}


def test_retro_points_rules():
    cur = {
        "comments": {"blocker_major_ratio": 0.3, "unclassified_ratio": 0.4},
        "pr": {"median_merge_hours": 24},
        "tickets": {"completion_rate": 0.5},
    }
    prev = {
        "comments": {"blocker_major_ratio": 0.2},
        "pr": {"median_merge_hours": 10},
    }
    lines = retro_points(cur, prev)
    text = "\n".join(lines)
    assert "80%" in text
    assert "blocker/major" in text
    assert "merge PR" in text
    assert "chưa phân loại" in text
```

- [ ] **Step 2: Chạy test fail** → `.venv/Scripts/python -m pytest tests/test_report.py -v`, Expected: import error.

- [ ] **Step 3: Viết `metrics/report.py`** theo Interfaces; dùng helper `_ratio(a, b)`. Tỷ lệ làm tròn 4 chữ số. `build_team_report` gọi lần lượt normalize → label → join `attach_ticket_keys` (project keys của team) → compute_difficulty → metrics; trend lặp `prev_months` tháng trước.

- [ ] **Step 4: Chạy test pass** → Expected: 5 passed.

- [ ] **Step 5: Commit**

```bash
git add metrics/report.py tests/test_report.py
git commit -m "feat: aggregate team report metrics and retro points"
```

---

### Task 8: Notebook báo cáo

**Files:**
- Create: `analysis.ipynb`, `tests/fixtures/teams.yml`, `tests/fixtures/teams/team-a/tickets-2026-01.csv`, `tests/fixtures/raw/{github,jira}.json`, `tests/test_notebook_smoke.py`

**Interfaces:**
- Consumes: `metrics.report.build_team_report`.
- Produces: notebook chạy được headless bằng nbconvert; tham số đọc từ biến môi trường `TEAM` (mặc định team đầu tiên trong `teams.yml`), `MONTH` (mặc định `YYYY-MM` tháng hiện tại), `DATA_DIR` (`data/raw`), `TEAMS_PATH` (`teams.yml`), `TEAMS_DIR` (`teams`).

- [ ] **Step 1: Tạo fixture** dùng cho smoke test

- `tests/fixtures/teams.yml`: team `team-a`, 1 member, github repo `o/r`, jira project `J`.
- `tests/fixtures/teams/team-a/tickets-2026-01.csv`: `key\nJ-1\n`.
- `tests/fixtures/raw/github.json`: 1 PR `o/r#1` (title `J-1 fix`, branch `j-1`, created/merged trong 2026-01, additions/deletions/files_changed đủ) + 1 `pr_comments` (`must fix`, author `alice`).
- `tests/fixtures/raw/jira.json`: 1 ticket `J-1` (done, closed trong 2026-01, points 3) + 1 `ticket_comments` (`バグです`, author `alice`).

- [ ] **Step 2: Viết `tests/test_notebook_smoke.py`**

```python
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_notebook_executes_on_fixtures(tmp_path):
    env = os.environ | {
        "TEAM": "team-a",
        "MONTH": "2026-01",
        "DATA_DIR": str(ROOT / "tests/fixtures/raw"),
        "TEAMS_PATH": str(ROOT / "tests/fixtures/teams.yml"),
        "TEAMS_DIR": str(ROOT / "tests/fixtures/teams"),
    }
    out = tmp_path / "out.ipynb"
    r = subprocess.run(
        [sys.executable, "-m", "jupyter", "nbconvert", "--to", "notebook",
         "--execute", str(ROOT / "analysis.ipynb"),
         "--output-dir", str(tmp_path), "--output", "out.ipynb"],
        env=env, capture_output=True, text=True,
    )
    assert r.returncode == 0, r.stderr
    assert out.exists()
```

- [ ] **Step 3: Chạy test fail** (chưa có notebook)

Run: `.venv/Scripts/python -m pytest tests/test_notebook_smoke.py -v` → Expected: FAIL.

- [ ] **Step 4: Viết `analysis.ipynb`**

Cells:
1. Markdown tiêu đề + ghi chú heuristic/rule-based, không đánh giá cá nhân.
2. Code: `%matplotlib inline`; đọc env params (`os.getenv`), in team + tháng.
3. Code: `report = build_team_report(team, month, data_dir=..., teams_path=..., teams_dir=...)`; in bảng tổng quan (completion, PR merged, per-member) từ `report["current"]`.
4. Code: in bảng phân bố nhãn comment; vẽ bar chart counts từ `report["current"]["comments"]["counts"]`.
5. Code: vẽ line chart trend theo tháng cho `blocker_major_ratio` và `median_merge_hours` từ `report["trend"]`.
6. Code: in bảng độ khó ticket và `tickets_with_blocker_ratio`, `open_too_long`.
7. Markdown: in các dòng `report["retro"]` dưới dạng bullet + câu giới hạn heuristic.

- [ ] **Step 5: Chạy smoke test pass**

Run: `.venv/Scripts/python -m pytest tests/test_notebook_smoke.py -v` → Expected: 1 passed. Chạy toàn bộ: `.venv/Scripts/python -m pytest -v` → Expected: all passed.

- [ ] **Step 6: Commit**

```bash
git add analysis.ipynb tests/fixtures tests/test_notebook_smoke.py
git commit -m "feat: add analysis notebook and fixture smoke test"
```

---

## Self-check sau khi viết

- Spec coverage: fetch 4 nguồn (Task 6), schema chuẩn hóa (Task 5), classify Nhật+Anh (Task 2), difficulty (Task 4), join (Task 3), config team + CSV tháng (Task 1), báo cáo theo team/tháng + retro (Task 7–8). Không còn khoảng trống đã biết.
- Giới hạn đã ghi trong spec: Azure không có additions/deletions rẻ → để `None`; keyword ngắn tiếng Anh dùng word boundary; `unclassified` hiển thị tỷ lệ.
