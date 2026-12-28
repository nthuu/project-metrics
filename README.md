# project-metrics

Báo cáo định kỳ (tháng) cho team tự cải thiện: thu thập PR + comment từ Azure DevOps, GitHub; ticket + comment từ Backlog (Nulab), Jira; phân loại comment theo mức độ nghiêm trọng, ước lượng độ khó ticket, join PR với ticket, rồi xuất báo cáo team-level (HTML tự chứa + Excel + CSV).

- Không dùng LLM hay API ngoài — phân loại bằng rule/keyword local (tiếng Nhật + tiếng Anh), độ khó bằng heuristic.
- Số liệu gộp theo team/tháng, **không** có bảng theo từng cá nhân, **không** xếp hạng giữa các team.

## Cài đặt

Yêu cầu Python 3.12.

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
```

## Cấu hình

1. Khai báo token: ưu tiên lấy từ biến môi trường của máy; biến nào thiếu hoặc rỗng mới lấy từ `.env` (copy `.env.example` thành `.env` rồi điền):

| Biến | Ý nghĩa |
|---|---|
| `AZURE_ORG`, `AZURE_PROJECT`, `AZURE_PAT` | Tổ chức, project (nhiều project thì phân tách bằng dấu phẩy, vd `projA,projB`; repo không có trong project bị bỏ qua) và Personal Access Token (đọc repo). Mặc định lấy **tất cả repo** trong từng project (định danh `<project>/<repo>`). Muốn giới hạn thì khai báo `azure.repos` trong `teams.yml`: `project/repo` chọn đúng project, tên trần `repo` tìm ở mọi project |
| `GITHUB_ORG`, `GITHUB_TOKEN` | Org GitHub (nhiều org phân tách bằng dấu phẩy) và token đọc repo. Mặc định lấy **tất cả repo** trong từng org; muốn giới hạn thì khai báo `github.repos` trong `teams.yml` (`owner/repo`) |
| `BACKLOG_SPACE`, `BACKLOG_API_KEY` | Space và API key của Backlog |
| `JIRA_BASE_URL`, `JIRA_EMAIL`, `JIRA_API_TOKEN` | Jira Cloud (vd `https://your-domain.atlassian.net`) |
| `JIRA_STORY_POINTS_FIELD` | Custom field ID story point (vd `customfield_10016`), có thể để trống |

2. Sửa `teams.yml`: khai báo từng team gồm `members` (số thành viên dùng tính chỉ số đầu người), repo Azure/GitHub, project Jira. Không khai báo `azure`/`github` (hoặc bỏ trống `repos`) = lấy tất cả repo trong mọi `AZURE_PROJECT` / `GITHUB_ORG`; `repos: []` = không lấy nguồn đó. Backlog không cần khai báo project: ticket được fetch theo ID (key trong CSV tháng và key trích từ PR); prefix project Backlog lấy từ các key trong CSV.

3. Danh sách ticket team làm trong tháng: `teams/<team>/tickets-YYYY-MM.csv`, cột `key`:

```csv
key
PROJ-123
PROJ-124
```

Danh sách này là phạm vi ticket của team trong tháng và là mẫu số tỷ lệ hoàn thành. Ticket ID gắn với PR mở/merge trong tháng được cộng thêm vào danh sách tháng đó (dedupe) và cũng tính vào mẫu số; `fetch.py` tự trích các key này từ `title`/`description`/`branch` của PR hoạt động trong `--from..--to` và fetch bổ sung từ Backlog/Jira.

## Chạy

### 1. Fetch dữ liệu

```bash
.venv/Scripts/python fetch.py --from 2026-01-01 --to 2026-12-31
```

Mặc định `--from` = 1/1 năm hiện tại, `--to` = hôm nay; `--sources` mặc định `azure,github,backlog,jira` (chọn ít nguồn hơn nếu cần). `--team team-a` hoặc `--team team-a,team-b` để chỉ fetch dữ liệu của các team đó (mặc định tất cả team). Mỗi team được fetch riêng, dữ liệu ghi vào `data/raw/<team>/<source>.json` (git-ignored). PR chỉ lấy của member trong team: GitHub lọc theo `members[].github` (login), Azure lọc theo `members[].azure` (`uniqueName`), so khớp không phân biệt hoa thường; member không có định danh nguồn đó thì không lấy PR của họ. Ticket vẫn lấy từ `teams/<team>/tickets-YYYY-MM.csv` và bổ sung key trích từ PR của team như cũ.

Phạm vi: item có hoạt động trong khoảng thời gian + item còn mở + mọi ticket key trong CSV tháng, kèm toàn bộ comment (pagination, retry).

### 2. Chạy báo cáo

```bash
.venv/Scripts/python report.py --team team-a                                  # mặc định: toàn bộ data (dải tháng từ tickets-YYYY-MM.csv)
.venv/Scripts/python report.py --team team-a --from-month 2026-01 --to-month 2026-12
.venv/Scripts/python report.py --team team-a --month 2026-12                  # báo cáo 1 tháng như cũ
```

`--team` mặc định là team đầu tiên trong `teams.yml`. Không truyền cờ tháng → báo cáo kỳ từ tháng đầu đến tháng cuối có file `teams/<team>/tickets-YYYY-MM.csv` (không có file nào → tháng hiện tại). `--from-month`/`--to-month` (env `FROM_MONTH`/`TO_MONTH`) chọn kỳ inclusive; chỉ truyền một đầu thì đầu còn lại lấy từ dải CSV. `--month` (env `MONTH`) là báo cáo 1 tháng như cũ và không dùng chung với `--from-month`/`--to-month`. Thư mục lấy từ env (hoặc cờ `--data-dir`, `--teams`, `--teams-dir`, `--processed-dir`, `--reports-dir`): `DATA_DIR` (mặc định `data/raw`; `report.py` đọc `DATA_DIR/<team>/` nếu có, không thì `DATA_DIR` cho layout phẳng/demo), `TEAMS_PATH` (`teams.yml`), `TEAMS_DIR` (`teams`), `PROCESSED_DIR` (`data/processed`), `REPORTS_DIR` (`reports`). Lệnh in tóm tắt + điểm retro, ghi `data/processed/*.csv`, sinh **HTML report tự chứa** và **Excel**: báo cáo 1 tháng `reports/<team>-<YYYY-MM>.html/.xlsx`; báo cáo kỳ `reports/<team>-<from>_<to>.html/.xlsx` (from == to dùng tên 1 tháng).

### 3. Báo cáo HTML và Excel

Mỗi lần chạy sinh một file HTML (`reports/<team>-<YYYY-MM>.html` cho 1 tháng, `reports/<team>-<from>_<to>.html` cho kỳ; đổi thư mục bằng env `REPORTS_DIR`): CSS/JS/chart SVG nằm hết trong file, mở trực tiếp bằng trình duyệt, không cần mạng hay server — gửi Slack/mail cho team như file Excel. Bảng chi tiết ticket/PR có lọc và sort. Báo cáo kỳ tổng hợp metric trên toàn kỳ, nhãn "Kỳ from – to", bảng chi tiết gồm ticket/PR của cả kỳ; báo cáo 1 tháng giữ trend 6 tháng như trước.

Cùng lần chạy đó sinh file Excel `reports/<team>-<suffix>.xlsx` (suffix `<from>_<to>` cho kỳ, `<YYYY-MM>` cho 1 tháng) cho manager theo dõi tiến độ: 6 sheet — `1 Tổng quan` (dashboard: 5 chart Excel native theo tháng — hiệu suất ticket, PR, thời gian xử lý trung vị, comment blocker/major, comment lặp lại — kèm bảng số liệu theo tháng và bảng top 10 comment lặp lại × từng tháng), `2 Ticket` (danh sách ticket trong kỳ + tổng hợp hoạt động), `3 Ticket theo tháng` (ticket active theo từng tháng trong cửa sổ xu hướng), `4 PR x Ticket` (PR trong kỳ × ticket liên kết, mỗi dòng một cặp), `5 Comment` (comment có nội dung trong kỳ, kèm nhãn nội dung + phase), `6 Phân loại comment` (bảng chéo nhãn nội dung × phase). Sheet `Nhật ký comment` cũ đã bỏ vì dữ liệu nằm trong `5 Comment` (có thêm nhãn + phase). Bảng dữ liệu là Excel Table (có lọc/sort sẵn); không có cột tác giả/assignee/reporter ở bất kỳ sheet nào; mọi giờ là UTC (ghi rõ `(UTC)` trên tiêu đề cột).

### 4. Data giả để chạy thử

```bash
.venv/Scripts/python make_demo_data.py --out demo --teams 2 --months 6 --seed 42
DATA_DIR=demo/raw TEAMS_PATH=demo/teams.yml TEAMS_DIR=demo/teams PROCESSED_DIR=demo/processed REPORTS_DIR=demo/reports .venv/Scripts/python report.py --team team-1 --month 2026-12
```

Generator deterministic theo `--seed`, sinh đủ 4 nguồn raw, `teams.yml`, CSV tháng, comment 7 nhãn, bot, review body rỗng, ký tự HTML để test escape. Output demo nằm trong `demo/` (git-ignored).

## Cách đọc số liệu

- **Nhãn comment** (`blocker`, `major`, `minor`, `nit`, `question`, `praise`, `unclassified`): khớp keyword theo thứ tự ưu tiên, từ khóa tiếng Anh khớp theo word boundary, tiếng Nhật khớp substring; không khớp vào `unclassified`. Sửa bảng keyword ở `metrics/classify.py`. Tỷ lệ `unclassified` cao = rule chưa đủ tốt, nên bổ sung từ khóa.
- **Phase comment** (`investigation`, `estimation`, `design`, `implementation`, `test`, `release`, `unknown`): phân loại từ nội dung comment bằng keyword tiếng Nhật + Anh (`PHASES`/`PHASE_KEYWORDS` trong `metrics/classify.py`), duyệt theo thứ tự phase, khớp đầu tiên thắng; không khớp vào `unknown`. `unclassified` (nhãn nội dung) và `unknown` (phase) là hai khái niệm độc lập; sheet 6 của Excel là bảng chéo nhãn × phase.
- **Kỳ báo cáo**: chế độ 1 tháng (`--month` / gọi `build_team_report(team, month)`) giữ nguyên: trend `prev_months + 1` tháng, retro so tháng trước. Chế độ kỳ (`--from-month`/`--to-month` hoặc mặc định toàn bộ data): scope ticket = hợp danh sách các tháng trong kỳ (dedupe), PR/comment lọc theo ngày trong kỳ, `current` tổng hợp trên biên kỳ, trend = các tháng trong kỳ, retro chỉ rule tuyệt đối (không so kỳ trước).
- **Comment lặp lại theo tháng** (`report["repeated_by_month"]`): gom nhóm comment cùng nội dung sau khi chuẩn hóa hoa/thường + khoảng trắng trên toàn cửa sổ tháng của `trend`, nhóm lặp lại khi xuất hiện ≥2 lần; đếm số lần xuất hiện và số nhóm lặp lại theo từng tháng (top 10 nhóm kèm số lần từng tháng). Ở chế độ `--month`, cửa sổ là 6 tháng xu hướng; `report["repeated"]` cũ vẫn chỉ tính trong kỳ báo cáo.
- **Độ khó ticket**: điểm = story point + 0.5×số comment + dòng thay đổi/100 + file/10 + ngày mở/7; mức `low` < 3, `medium` < 8, còn lại `high` (`DIFFICULTY_LOW`/`DIFFICULTY_HIGH` trong `metrics/difficulty.py`). Báo cáo luôn hiển thị điểm trung bình từng thành phần. Mọi metric ticket chỉ tính trên đúng danh sách ticket của tháng đó.
- **Lọc comment**: bot bị loại một lần ở `classify.filter_comments` (gắn thêm `label` và `phase`); metric luồng review (first review, comments/PR) tính cả review body rỗng, metric chất lượng chỉ tính comment có nhãn.
- **Loại trừ mặc định**: Epic/Sub-task/Sub-issue không tính vào ticket (`EXCLUDED_ISSUE_TYPES` trong `metrics/report.py`); Backlog status `Resolved` (id 3) và `Closed` (id 4) đều tính là done.
- **Giới hạn**: heuristic/rule nên có thể sai (câu lịch sự tiếng Nhật, từ khóa bị chia số nhiều...); Azure DevOps không có additions/deletions nên PR Azure không tham gia median kích thước PR.

## Test

```bash
.venv/Scripts/python -m pytest -q
```

## Cấu trúc

```
fetch.py              # CLI fetch 4 nguồn -> data/raw/<team>/*.json
report.py             # CLI tạo báo cáo -> data/processed/*.csv + reports/*.html + reports/*.xlsx
metrics/config.py     # đọc teams.yml, CSV ticket tháng, env
metrics/normalize.py  # raw JSON -> DataFrame (UTC, schema chung, ghi CSV an toàn)
metrics/classify.py   # rule phân loại comment + phase (Nhật + Anh)
metrics/join.py       # tách mã ticket từ PR, join PR-ticket
metrics/difficulty.py # heuristic độ khó ticket
metrics/report.py     # pipeline: scope -> classify -> join -> difficulty -> metrics, retro, export CSV
metrics/html_report.py # HTML report tự chứa (SVG chart, bảng sort/filter)
metrics/excel_report.py # 6 sheet Excel cho manager: dashboard 5 chart native + bảng Excel Table, UTC naive, chặn formula
make_demo_data.py     # sinh data giả deterministic để chạy thử report
```

Design: `docs/superpowers/specs/2026-12-26-project-metrics-design.md`, `docs/superpowers/specs/2026-12-26-html-report-design.md`, `docs/superpowers/specs/2026-12-28-excel-report-design.md`, `docs/superpowers/specs/2026-12-28-range-report-design.md`, `docs/superpowers/specs/2026-12-28-excel-dashboard-design.md`
