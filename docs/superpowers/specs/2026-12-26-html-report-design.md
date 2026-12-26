# Design: HTML report tự chứa cho team

Ngày: 2026-12-26

## Ý định

Team xem báo cáo tháng trên trình duyệt thay cho Excel: mỗi team + tháng ra một file `.html` duy nhất, gửi Slack/mail và mở trực tiếp là đọc được. Về sau khi cần báo cáo cho manager thì vẫn làm Excel riêng từ `data/processed/*.csv` (ngoài phạm vi thiết kế này).

## Mục tiêu

- Một module mới sinh file HTML tự chứa từ `report` (kết quả `build_team_report`): CSS, JS, chart nằm hết trong một file; mở offline bằng double-click, không server, không gọi mạng.
- Nội dung theo đúng số liệu báo cáo hiện có: tổng quan, dòng chảy PR, chất lượng comment (nhãn + ví dụ ẩn tác giả), ticket (độ khó + loại/status + open too long), xu hướng 6 tháng, điểm retro, và bảng chi tiết ticket/PR từ `report["frames"]`.
- Notebook gọi sinh HTML cuối cùng, cạnh việc ghi CSV.

## Không nằm trong phạm vi (non-goals)

- Không tạo Excel từ code (làm riêng sau từ CSV).
- Không web server/dashboard động, không lọc nhiều team/tháng trên một trang; một file = một team + một tháng.
- Không CDN, không tải font/JS từ mạng.
- Không quay lại đọc raw API; dữ liệu lấy từ `report` và các frame đã scope/label.

## Anti-goals

- Comment/ticket text làm vỡ trang hoặc chạy script khi mở (XSS).
- File HTML gửi team mà vẫn cần internet hoặc thư mục CSV đi kèm mới xem được.

## Quyết định thiết kế

- **Chart vẽ bằng inline SVG sinh từ Python** (không nhúng Chart.js). Lý do: file tự chứa thật sự, không phụ thuộc CDN hay vendor thêm vài trăm KB JS vào repo; test được bằng assert trên SVG. Chart tĩnh, hover dùng `<title>` native của SVG. Nếu sau này cần tương tác phong phú (zoom, tooltip chi tiết) thì đổi sang Chart.js vendored — để sau.
- **Bảng chi tiết có sort/filter nhẹ bằng JS thuần nhúng trong file** (~30 dòng): click header để sort, ô search để lọc — đủ thay thao tác Excel, không cần thư viện.
- **Module**: `metrics/html_report.py` với interface duy nhất `write_html_report(report, out_dir, filename=None) -> Path`; mặc định ghi `reports/<team>-<YYYY-MM>.html`. `reports/` thêm vào `.gitignore` (chứa text nội bộ).
- **Nội dung file** (một cột, tiếng Việt, có anchor mục lục):
  1. Header: team, tháng, ngày sinh file, ghi chú heuristic/không đánh giá cá nhân.
  2. KPI cards: completion rate, ticket đóng, ticket đóng/thành viên, PR mở, PR merge, PR merge/thành viên, tỷ lệ PR gắn ticket.
  3. Dòng chảy PR: median merge hours, first review hours, comments/PR, PR size.
  4. Comment: bar chart 7 nhãn, tỷ lệ blocker/major + unclassified, bảng ví dụ comment (ẩn tác giả).
  5. Ticket: bar chart độ khó low/medium/high + ngưỡng, bảng điểm TB thành phần, type/status, open too long, ticket→merge days, PR/ticket.
  6. Xu hướng 6 tháng: line chart blocker/major ratio, line chart median merge hours, bảng số từng tháng.
  7. Retro: bullet từ `report["retro"]` + ghi chú kiểm chứng.
  8. Bảng chi tiết: ticket (key, type, status, points, difficulty level/score, closed) và PR (repo, number, title, state, created, merged_at, ticket_keys) từ `frames`.
- **An toàn khi render**: mọi text (title, body comment, retro, tên team) escape HTML qua `html.escape`; JSON/JS nhúng (nếu dùng) escape `<` thành `\u003c`; không chèn text thô vào `<script>`. Không có URL ngoài trong template.
- **Xử lý None/rỗng**: giá trị `None` hiển thị `—`; team/tháng không có dữ liệu vẫn sinh file với bảng rỗng và thông báo.
- **Notebook**: thêm biến `REPORTS_DIR` (env, mặc định `reports`), gọi `write_html_report(report, REPORTS_DIR)` sau `write_processed_csvs`.

## Data giả để test

- Script `make_demo_data.py` (CLI): `python make_demo_data.py --out demo --teams 2 --months 6 --seed 42`.
- Ghi ra thư mục riêng (mặc định `demo/`, git-ignored): `demo/teams.yml`, `demo/teams/<team>/tickets-YYYY-MM.csv`, `demo/raw/{github,jira,azure,backlog}.json` — đủ cả 4 nguồn, đúng schema raw hiện có.
- Deterministic theo `--seed` để kết quả ổn định; nội dung đa dạng để chạy thử mọi thứ:
  - 2 team số thành viên khác nhau (vd 3 và 6), mỗi team repo/project riêng;
  - 6 tháng gần tháng kết thúc; ticket Story/Bug/Epic/Sub-task, điểm, trạng thái mở/đóng (Jira done + Backlog Resolved/Closed), ticket mở quá 30 ngày, ticket ngoài danh sách tháng;
  - PR gắn ticket qua title/description/nhánh (có mã viết thường, nhiều mã), PR merged/open, có/không size (Azure null);
  - comment Nhật + Anh đủ 7 nhãn, comment unclassified, bot comment, review approve body rỗng, comment có ký tự HTML (`<script>`, `=cmd()` đầu dòng) để test escape;
  - vài ngày để trend nhiều tháng lên xuống.
- Test `tests/test_demo_data.py`: chạy generator ra `tmp_path`, rồi chạy `build_team_report` + `write_processed_csvs` + `write_html_report` cho từng team/tháng, assert không lỗi và report có dữ liệu (PR, ticket, comment đủ nhãn).
- Cách dùng tay: `DATA_DIR=demo/raw TEAMS_PATH=demo/teams.yml TEAMS_DIR=demo/teams` khi chạy `analysis.ipynb`.

## Test

- `tests/test_html_report.py`: tạo report từ fixture team/tháng (dùng dữ liệu giống test_report), gọi `write_html_report`, assert file tồn tại; có team/tháng; có `<svg` chart; comment chứa `<script>alert(1)</script>` được escape (không có thẻ script thô đó); không có `http://`/`https://` trong output với fixture không chứa URL; bảng chi tiết có key ticket/PR; `None` hiển thị `—`; thư mục đích được tạo nếu chưa có.
- Cập nhật `tests/test_notebook_smoke.py`: assert file HTML trong `REPORTS_DIR` được sinh.

## Phần để builder tự quyết

- Kích thước/màu chart, bố cục CSS, thứ tự sắp xếp mặc định của bảng.
- Cách chia trăm/nghìn, số chữ số thập phân khi hiển thị.
- Chi tiết hàm vẽ SVG từng chart (bar ngang/dọc, line có điểm).
