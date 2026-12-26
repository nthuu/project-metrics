# Design: Báo cáo chất lượng team từ PR và ticket

Ngày: 2026-12-26

## Ý định và lý do

Nhiều team, mỗi team cần báo cáo định kỳ hàng tháng để tự cải thiện: nhìn thấy công việc chậm ở đâu, ticket khó đến mức nào, và review đang gặp loại vướng mắc gì (blocker, major, minor, nit...).

Báo cáo tổng hợp toàn team, không xếp hạng cá nhân, không so xếp hạng giữa các team. Mục tiêu là retro, không phải đánh giá lương/thưởng.

Dữ liệu lấy từ 4 nguồn:

| Nguồn | Loại | Nội dung |
|---|---|---|
| Azure DevOps | PR | pull request, thread comment, reviewer |
| GitHub (github.com) | PR | pull request, review comment, issue comment, review |
| Backlog (Nulab) | ticket | issue, comment |
| Jira | ticket | issue, comment |

PR gắn với ticket qua mã ticket Backlog/Jira (`PROJ-123`) xuất hiện trong title, description hoặc tên nhánh PR. Không hỗ trợ `AB#123` (Azure Boards không phải nguồn ticket).

Mỗi team có số thành viên khác nhau, nên chỉ số thông lượng quy về đầu người (chia theo số thành viên team). Mỗi tháng, team có một danh sách ticket cố định (CSV) là phạm vi ticket team làm trong tháng.

## Mục tiêu

- Fetch PR + toàn bộ comment từ Azure DevOps và GitHub theo repo của các team.
- Fetch ticket + toàn bộ comment từ Backlog và Jira cho các ticket trong danh sách tháng + ticket có hoạt động trong kỳ.
- Phân loại comment theo mức độ nghiêm trọng bằng rule/keyword local (tiếng Nhật + tiếng Anh).
- Ước lượng độ khó ticket bằng heuristic từ dữ liệu có sẵn, không dùng LLM.
- Join PR với ticket qua mã ticket.
- Notebook phân tích chạy theo team + tháng, xuất báo cáo team-level: số liệu, bảng, biểu đồ xu hướng nhiều tháng của team.

## Không nằm trong phạm vi (non-goals)

- Không xếp hạng hay bảng theo từng cá nhân.
- Không xếp hạng giữa các team.
- Không dự đoán velocity hay lập kế hoạch sprint.
- Không dùng LLM hay API ngoài; tất cả xử lý local.
- Không web dashboard, không real-time, không database server.
- Không gửi thông báo tự động (Slack/email).

## Anti-goals (làm ra vẫn coi như thất bại)

- Báo cáo bị dùng để soi từng người — mọi bảng gộp theo team/kỳ/repo, không có bảng theo tác giả.
- Phân loại "đoán bừa" để trông đầy đủ — comment không khớp rule phải vào nhãn `unclassified`, và báo cáo nêu rõ tỷ lệ này.
- Token hoặc dữ liệu nội bộ bị commit lên git.

## Ràng buộc

- Token/API key đặt trong file `.env` (git-ignored). Có `.env.example` mô tả từng biến.
- Khoảng thời gian lấy dữ liệu cấu hình được, mặc định từ 1/1 của năm hiện tại đến hôm nay.
- Comment là tiếng Nhật hoặc tiếng Anh.
- Chạy local bằng Python; Jupyter cho phần phân tích/báo cáo.
- Dữ liệu raw lưu ở `data/` (git-ignored) vì là dữ liệu nội bộ.
- Config team và danh sách ticket tháng nằm trong repo (chỉ chứa tên/mã, không chứa nội dung comment/ticket).

## Phương án đã cân nhắc

1. **All-in-one notebook** — fetch và phân tích chung một notebook. Ít file nhất nhưng sửa chart cũng chạy lại fetch, khó retry khi API lỗi giữa chừng.
2. **Fetch tách khỏi phân tích (đã chọn)** — một script CLI lo 4 nguồn, ghi raw JSON; notebook chỉ đọc file local để gán nhãn, join, vẽ chart theo từng team/tháng. Chạy fetch một lần mỗi kỳ cho mọi team, sửa phân tích offline thoải mái, sau này cron được.
3. **Như 2 nhưng lưu SQLite** — join bằng SQL gọn hơn nhưng thêm thứ phải bảo trì; cỡ dữ liệu một năm thì pandas đọc JSON/CSV là đủ.

Chọn phương án 2.

## Cấu trúc dự án

```
.env.example
.gitignore              # .env, data/, .ipynb_checkpoints/
requirements.txt        # requests, python-dotenv, pyyaml, pandas, matplotlib, jupyter
teams.yml               # khai báo các team
teams/
  <team>/tickets-YYYY-MM.csv   # danh sách ticket team làm trong tháng, cột key
fetch.py                # CLI fetch 4 nguồn -> data/raw/*.json
metrics/
  __init__.py
  config.py             # đọc teams.yml, danh sách ticket CSV, .env
  normalize.py          # raw JSON -> DataFrame chuẩn (tickets, prs, comments)
  classify.py           # keyword rules (Nhật + Anh), bảng keyword dễ sửa
  difficulty.py         # heuristic độ khó ticket
  join.py               # tách mã ticket từ PR, join PR-ticket
analysis.ipynb          # đọc data/raw, chọn team + tháng, xuất báo cáo
data/raw/               # azure.json github.json backlog.json jira.json (git-ignored)
data/processed/         # comments_classified.csv, tickets.csv, prs.csv (git-ignored)
```

## Config team (`teams.yml`)

```yaml
teams:
  team-a:
    members:
      - name: alice
        github: alice-gh
        azure: alice@example.com
        backlog: alice
        jira: alice@example.com
    azure:
      repos: [repo1, repo2]
    github:
      repos: [org/repo1]
    backlog:
      projects: [PROJ]
    jira:
      projects: [ABC]
```

- `members` dùng để lấy số thành viên team (mẫu số của chỉ số đầu người) và tùy chọn lọc PR/comment theo tác giả thuộc team khi repo dùng chung giữa nhiều team. Handle từng nguồn có thể vắng nếu không cần lọc theo tác giả.
- Repo/project khai theo team; fetch gom toàn bộ repo/project của mọi team.
- Danh sách ticket tháng: `teams/<team>/tickets-YYYY-MM.csv`, cột `key` (mã ticket Backlog/Jira), mỗi mã một dòng. Là phạm vi ticket team làm trong tháng; cũng là mẫu số tính tỷ lệ hoàn thành.

## Fetch (`fetch.py`)

CLI: `python fetch.py [--from YYYY-MM-DD] [--to YYYY-MM-DD] [--sources azure,github,backlog,jira]`.
Mặc định `--from` = 1/1 năm hiện tại, `--to` = hôm nay.

**Phạm vi thời gian**: lấy item có hoạt động trong khoảng (tạo mới hoặc cập nhật) cộng toàn bộ item còn mở, và toàn bộ lịch sử comment của item đó (kể cả comment ngoài khoảng). Ngoài ra luôn lấy các ticket key có trong CSV tháng thuộc khoảng thời gian. Mọi metric gom kỳ theo ngày sự kiện (ticket tạo theo ngày tạo, ticket đóng theo ngày đóng, PR merge theo ngày merge), không theo ngày fetch.

Mỗi nguồn là một hàm độc lập, trả dữ liệu chuẩn hóa ra JSON cùng tên nguồn trong `data/raw/`. Có pagination, retry với backoff khi 429/5xx, và in tổng kết số bản ghi mỗi nguồn.

Biến môi trường:

- Backlog: `BACKLOG_SPACE`, `BACKLOG_API_KEY`.
- Jira: `JIRA_BASE_URL`, `JIRA_EMAIL`, `JIRA_API_TOKEN`.

Repo Azure/GitHub và project Backlog/Jira lấy từ `teams.yml`. Token Azure/GitHub lấy từ `.env`: `AZURE_PAT`, `GITHUB_TOKEN` (GitHub là github.com, không cần base URL cấu hình).

Ghi chú API (dùng REST trực tiếp bằng `requests`, không cần SDK):
- Azure DevOps: Pull Requests + PR Threads (comments nằm trong threads).
- GitHub: `/repos/{owner}/{repo}/pulls`, `/pulls/{n}/comments`, `/pulls/{n}/reviews`, `/issues/{n}/comments`.
- Backlog: `/api/v2/issues`, `/api/v2/issues/{key}/comments` (API key truyền qua query).
- Jira: REST `/rest/api/3/search` (JQL theo project + `updated >= ...`) + `/issue/{key}/comment`; ticket trong CSV tháng lấy theo key trực tiếp.

## Dữ liệu chuẩn hóa

**tickets** (một dòng một ticket): `source`, `key`, `project`, `title`, `status`, `status_category` (done/khác), `type`, `priority`, `points`, `created`, `updated`, `closed`, `assignee`, `reporter`, `labels`.

**ticket_comments**: `source`, `ticket_key`, `author`, `created`, `body`, `is_bot`.

**prs** (một dòng một PR): `source`, `repo`, `number`, `title`, `description`, `branch`, `author`, `state`, `created`, `merged_at`, `closed_at`, `reviewers`, `files_changed`, `additions`, `deletions`, `commits_count`, `ticket_keys` (tách từ title/description/branch).

**pr_comments**: `source`, `repo`, `pr_number`, `kind` (`review_comment` / `review_summary` / `issue_comment`), `author`, `created`, `file_path` (nếu có), `body`, `is_bot`.

**Quy ước ticket**: mặc định bỏ Epic và Sub-task/Sub-issue khỏi đếm (danh sách loại cấu hình được). "Đóng" = `status_category = done` (Jira `statusCategory = Done`; Backlog map theo nhóm status đóng). Story point: Jira custom field ID cấu hình được, Backlog dùng `estimatedHours` nếu có; vắng thì bỏ khỏi heuristic.

## Phân loại comment (rule/keyword, local)

Nhãn cố định: `blocker`, `major`, `minor`, `nit`, `question`, `praise`, `unclassified`.

Cách gán: so khớp substring keyword (không cần tokenizer cho tiếng Nhật) theo thứ tự ưu tiên, nhãn đầu tiên khớp thắng:
`blocker` → `major` → `minor` → `nit` → `question` → `praise` → `unclassified`.

Keyword (ví dụ khởi đầu, đặt ở một bảng trong `metrics/classify.py` để team sửa dần):

| Nhãn | Tiếng Anh | Tiếng Nhật |
|---|---|---|
| blocker | blocker, blocking, must fix, cannot merge, do not merge | ブロッカー, 必須, 致命的, マージできない |
| major | bug, broken, crash, security, incorrect, wrong | バグ, 不具合, 誤り, 間違い, 重大 |
| minor | minor, suggestion, could, improvement | 軽微, 改善, 提案, できれば |
| nit | nit, typo, naming, style, formatting | 些細, タイポ, 誤字, 表記, スタイル |
| question | `?`, `？`, why, how, clarify | なぜ, どうして, 確認, 質問 |
| praise | LGTM, looks good, nice, thanks, great | ありがとう, 素晴らしい, いいね |

- Không phân biệt hoa/thường với tiếng Anh. Từ khóa ngắn dễ đụng (như `could`, `style`, `?`) được viết cẩn thận để tránh khớp bừa; cần spot-check.
- Comment của bot bị loại trước khi phân loại: danh sách `is_bot` tên tài khoản bot phổ biến (dependabot, github-actions, azure-pipelines...) + tên có hậu tố `[bot]`, cấu hình được.
- Comment rỗng hoặc chỉ có emoji/ký hiệu không tính.

Giới hạn chấp nhận: câu lịch sự kiểu `〜していただけますか`, mỉa mai, viết tắt có thể bị gán nhầm hoặc vào `unclassified`. Báo cáo luôn kèm tỷ lệ `unclassified` để biết độ tin cậy.

## Độ khó ticket (heuristic)

Không có LLM, nên ước lượng bằng các dấu hiệu có sẵn, mỗi ticket ra điểm độ khó gồm:

- story point / estimate nếu ticket có.
- số comment trên ticket (thảo luận nhiều = mơ hồ/nhiều vướng mắc).
- số PR liên quan và tổng dòng thay đổi (`additions + deletions`) của các PR đó.
- số file thay đổi.
- thời gian từ mở đến đóng ticket.

Chia mức `low` / `medium` / `high` theo ngưỡng cấu hình trong notebook (mặc định: chia theo phân vị hoặc ngưỡng cố định, ghi rõ trong báo cáo). Điểm luôn hiển thị tách thành phần để team thấy vì sao ra mức đó.

## Join PR ↔ ticket

Tách mã ticket từ `title`, `description`, `branch` của PR bằng regex theo tiền tố project trong cấu hình (Backlog + Jira project keys), vd `\b(PROJ|ABC)-\d+\b`. Một PR có thể gắn nhiều ticket. PR không gắn ticket gom vào nhóm "không có ticket" và vẫn tính trong thống kê PR. Ticket ngoài danh sách tháng của team không tính vào phần ticket của team đó.

## Nội dung báo cáo (`analysis.ipynb`)

Chọn team + tháng (mặc định tháng hiện tại). Báo cáo gồm, tất cả gộp theo team/kỳ, không tách theo tác giả:

1. **Tổng quan kỳ**: số ticket trong danh sách tháng, số ticket đóng trong tháng, tỷ lệ hoàn thành, số PR mở, số PR merge, tỷ lệ PR gắn ticket; chỉ số thông lượng quy đầu người (ticket đóng/thành viên, PR merge/thành viên).
2. **Dòng chảy PR**: thời gian mở → merge (median), thời gian đến review đầu tiên (median), số vòng review (số review/comment thread), kích thước PR (file, dòng), xu hướng theo tháng.
3. **Chất lượng review (comment)**: phân bố 7 nhãn trên PR comment + ticket comment, tỷ lệ `blocker + major`, tỷ lệ `unclassified`, xu hướng theo tháng. Kèm vài comment ví dụ (ẩn tên tác giả) để đối chiếu rule.
4. **Ticket**: lượng ticket theo loại/status, lead time tạo → đóng, phân bố độ khó `low/medium/high`, ticket mở quá lâu.
5. **Liên kết**: ticket → số PR, thời gian ticket đến PR merge, tỷ lệ ticket có blocker/major comment.
6. **Điểm cần bàn trong retro**: vài dòng tự động rút từ số liệu (vd tháng này tỷ lệ blocker tăng, PR median lớn hơn tháng trước), kèm giới hạn: heuristic, cần team kiểm chứng.

Kết thúc notebook ghi `data/processed/*.csv` (tickets, prs, comments đã gán nhãn) để lần sau đọc lại không phải chạy lại toàn bộ file. Có thể export HTML bằng `jupyter nbconvert` để gửi team (không bắt buộc trong code).

## Phần để builder tự quyết

- Chi tiết phân trang/retry từng API, tên trường cụ thể của từng nguồn ánh xạ sang schema chung (một số trường có thể thiếu ở nguồn này hoặc nguồn kia, để trống).
- Thứ tự ưu tiên từ khóa cụ thể khi nhiều từ khóa trùng.
- Cỡ chart, màu, bố cục notebook.
- Cách biểu diễn kỳ mặc định: tháng.
- Viết `.env.example` và `.gitignore`.
