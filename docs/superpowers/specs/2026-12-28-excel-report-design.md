# Design: Báo cáo Excel cho manager (6 bảng, phân loại comment theo phase)

Ngày: 2026-12-28

## Ý định và lý do

Manager cần theo dõi tiến độ theo tháng ở dạng Excel: mỗi team + tháng một file, gồm 6 sheet, mỗi sheet một bảng dữ liệu dòng để lọc/sort/pivot. HTML hiện có phục vụ team retro; file Excel bổ sung góc nhìn chi tiết cho manager: danh sách ticket kèm tổng hợp hoạt động, ticket active theo tháng, nhật ký comment ticket, PR trong kỳ × ticket liên kết, danh sách comment, và phân loại comment theo nhóm nội dung × phase dự án.

Phase dự án (`investigation`, `estimation`, `design`, `implementation`, `test`, `release`) không có trong dữ liệu nguồn (ticket/PR/comment không có trường phase/milestone/iteration). Phase được suy ra từ **nội dung comment** bằng rule/keyword local, cùng triết lý với nhãn nội dung hiện có: không dùng LLM/API ngoài, không khớp thì để `unknown`.

## Mục tiêu

- `report.py` sinh thêm `reports/<team>-<YYYY-MM>.xlsx` (cùng `REPORTS_DIR` với HTML) bên cạnh CSV + HTML; 6 sheet, mỗi sheet một Excel Table thật (header, filter/sort, dòng tiêu đề cố định).
- Tái dùng `report` từ `build_team_report` (frames đã scope/label, `month_keys`, `trend`, `links`); không đọc lại raw/CSV, không fetch lại.
- Phân loại phase từ nội dung comment bằng bảng keyword JP + EN chỉnh sửa được; mỗi comment một phase, ưu tiên theo thứ tự phase; không khớp → `unknown`.
- Không có cột tác giả / assignee / reporter ở bất kỳ sheet nào.

## Không nằm trong phạm vi (non-goals)

- Không thay đổi HTML report, không đổi cách tính metric hiện có, không đổi fetch/raw schema.
- Không thêm sheet tổng quan hay sheet chart ngoài 6 bảng đã chốt.
- Không thay đổi metric comment hiện có (counts/ratios của 7 nhãn giữ nguyên); chỉ thêm cột `phase` vào frame comment.
- Không thêm bảng hoặc cột theo cá nhân.

## Anti-goals

- Text từ API (title, body comment) chạy thành công thức khi mở Excel, hoặc làm hỏng file (ký tự điều khiển, chuỗi quá dài).
- Excel bị dùng để soi từng người: mọi sheet chỉ có dữ liệu team/kỳ, không cột người.
- Phase bị "đoán bừa": không khớp keyword thì vào `unknown`; bảng 6 luôn có cột `unknown` và tổng để thấy độ phủ.

## Ràng buộc

- Không dùng LLM/API ngoài.
- Module mới `metrics/excel_report.py` với interface `write_excel_report(report, out_dir="reports", filename=None) -> Path`, đối xứng `write_html_report`. `report.py` chỉ import hàm public từ module metrics.
- Mọi timestamp là UTC. Excel không lưu timezone: ghi datetime naive đã đổi từ UTC, nhãn cột có `(UTC)`.
- Dependency mới duy nhất: `openpyxl` (thêm vào `requirements.txt`).
- Tên sheet ≤ 31 ký tự, không chứa `[]:*?/\`; header mỗi bảng không rỗng và không trùng trong cùng bảng (yêu cầu của Excel Table).

## Phương án đã cân nhắc

1. **Module riêng + openpyxl (đã chọn)** — `write_excel_report` dựng 6 sheet từ `report`, tạo Excel Table thật, style header, freeze, độ rộng cột, wrap text, chặn formula injection. Đánh đổi: thêm 1 dependency và code format; bù lại file dùng được ngay cho manager.
2. **Module riêng + xlsxwriter** — write-only, tạo Excel Table native, nhưng không đọc lại được bằng chính nó và ít quen thuộc hơn openpyxl; dữ liệu vài trăm dòng không có lợi thế rõ.
3. **pandas `to_excel` tối giản** — ít code nhất nhưng gần như không format được, không có Excel Table tử tế, comment dài khó đọc.

Chọn phương án 1.

## Quyết định thiết kế

### Cấu trúc module và output

- `metrics/excel_report.py`:
  - `write_excel_report(report: dict, out_dir="reports", filename: str | None = None) -> Path`
  - File mặc định: `<out_dir>/<team>-<month>.xlsx`; tự tạo thư mục đích (`mkdir(parents=True, exist_ok=True)`); trả về `Path` (giống `write_html_report`).
  - Tách phần dựng dữ liệu bảng (hàm thuần, test được không cần workbook) khỏi phần ghi/format workbook.
- `report.py`: gọi `write_excel_report(report, args.reports_dir)` sau `write_html_report`, in thêm dòng `Excel: <path>`; cập nhật mô tả CLI.
- `requirements.txt`: thêm `openpyxl`.
- `metrics/report.py`: `build_team_report` trả thêm 2 key top-level, không đổi key cũ:
  - `month_keys_by_month`: `dict[ym, set[str]]` cho các tháng trong `trend` (đã gồm key CSV ∪ key từ PR hoạt động tháng đó).
  - `links`: DataFrame liên kết PR–ticket (cột `ticket_key`, `pr_source`, `repo`, `number`) — hiện đang có nội bộ nhưng chưa trả ra.
  - `report["month_keys"]` vẫn là set của tháng báo cáo (giữ tương thích HTML/test).
- Không thêm key vào `report["frames"]` (test hiện assert đúng 4 key); `frames` comment có thêm cột `phase` do thay đổi `filter_comments`.

### Phân loại phase

Trong `metrics/classify.py`:

- `PHASES = ["investigation", "estimation", "design", "implementation", "test", "release"]`
- `PHASE_UNKNOWN = "unknown"`
- `PHASE_KEYWORDS: dict[str, list[str]]` — thứ tự key = thứ tự ưu tiên (giống `KEYWORDS`); bảng chỉnh sửa được.
- `classify_phase(body: str) -> str | None`:
  - Body không có ký tự chữ/số (`\w`) → `None` (cùng định nghĩa rỗng như `classify_comment`).
  - Duyệt `PHASE_KEYWORDS` theo thứ tự; phase đầu tiên có keyword khớp thắng.
  - Không khớp phase nào → `PHASE_UNKNOWN`.
  - Matching dùng đúng helper `_match` hiện có: keyword ASCII dạng `[a-z0-9 ]+` khớp theo word boundary, còn lại (tiếng Nhật, dấu câu) khớp substring; không phân biệt hoa/thường.
- `filter_comments` thêm cột `phase = body.fillna("").map(classify_phase)` bên cạnh `label`. Comment rỗng giữ hàng với `label=None`, `phase=None`. Phase độc lập với nhãn nội dung (một comment có cả hai).
- Bảng keyword nháp ban đầu (sẽ tinh chỉnh như `KEYWORDS`):

| Phase | Keyword |
|---|---|
| investigation | `investigate`, `investigation`, `research`, `analyze`, `analysis`, `spike`, `root cause`, `requirement`, `requirements`, `調査`, `分析`, `要件`, `ヒアリング`, `原因` |
| estimation | `estimate`, `estimation`, `estimated`, `man-day`, `man day`, `見積`, `工数`, `規模` |
| design | `design`, `spec`, `specification`, `architecture`, `設計`, `仕様`, `画面設計`, `基本設計`, `詳細設計`, `アーキテクチャ` |
| implementation | `implement`, `implementation`, `implemented`, `coding`, `commit`, `実装`, `コーディング`, `コミット`, `プッシュ`, `コード変更` |
| test | `test`, `tests`, `tested`, `testing`, `qa`, `verify`, `verification`, `regression`, `unit test`, `integration test`, `テスト`, `検証`, `動作確認`, `単体テスト`, `結合テスト` |
| release | `release`, `released`, `deploy`, `deployed`, `deployment`, `production`, `rollout`, `rollback`, `リリース`, `デプロイ`, `本番`, `公開`, `展開`, `ロールバック` |

Cố ý không đưa `確認`, `修正` vào bảng nháp vì rất phổ biến trong comment review thường ngày (sẽ làm loãng phase); có thể thêm sau khi tune.

Hệ quả: `pr_comments_classified.csv` và `ticket_comments_classified.csv` (processed CSV) có thêm cột `phase`.

### Quy tắc chung cho 6 sheet

- Một workbook cho một team + tháng; 6 sheet theo đúng thứ tự bên dưới, tên sheet ghi trong từng mục.
- Hàng 1 là header; dữ liệu từ hàng 2. Mỗi sheet là một Excel Table (ListObject) với displayName ASCII duy nhất (`Table1Ticket`, `Table2TicketByMonth`, `Table3CommentLog`, `Table4PRTicket`, `Table5Comments`, `Table6CommentClass`), style có sọc dòng, có nút lọc/sort. `ws.freeze_panes = "A2"`.
- Sheet không có dòng dữ liệu: vẫn ghi header + style, bỏ qua ListObject (Excel Table cần ít nhất 1 dòng dữ liệu), đặt auto_filter trên hàng header. Không crash.
- Header tiếng Việt đúng như liệt kê dưới đây; không có cột tác giả/assignee/reporter.
- Timestamp: datetime naive UTC (đổi từ tz-aware UTC); number format `yyyy-mm-dd hh:mm`; header có `(UTC)`.
- Giá trị thiếu (`None`, `NaN`, `NaT`) → ô trống (`None`), không ghi `"None"`/`"nan"`. Số lưu dạng number (không phải text). Số đếm là int; điểm độ khó và lead time làm tròn 2 chữ số thập phân.
- Không dùng công thức Excel; mọi tổng tính sẵn trong Python. Không merge cell.
- Thứ tự dòng mặc định như ghi trong từng sheet; manager vẫn lọc/sort được trong Excel.

### Sheet 1 — `1 Ticket` (Table1Ticket)

Ticket trong danh sách tháng báo cáo kèm tổng hợp hoạt động.

Header: `Key`, `Nguồn`, `Loại`, `Tiêu đề`, `Status`, `Priority`, `Points`, `Tạo lúc (UTC)`, `Cập nhật lúc (UTC)`, `Đóng lúc (UTC)`, `Lead time (ngày)`, `Độ khó`, `Điểm độ khó`, `Số comment`, `Comment blocker/major`, `Số PR liên kết`.

- Dòng: `frames["tickets"]` có `key` thuộc `report["month_keys"]`; key trong danh sách tháng nhưng không có record ticket bị bỏ qua (giống bảng chi tiết HTML). Sắp theo `Key` tăng dần.
- Cột trực tiếp từ ticket: `Key`, `Nguồn` (source), `Loại` (type), `Tiêu đề` (title), `Status`, `Priority`, `Points`, `Tạo lúc (UTC)` (created), `Cập nhật lúc (UTC)` (updated), `Đóng lúc (UTC)` (closed), `Độ khó` (difficulty_level), `Điểm độ khó` (difficulty_score, làm tròn 2).
- `Lead time (ngày)` = `(closed - created)`/86400 ngày khi cả `closed` và `created` có giá trị, làm tròn 2; chưa đóng → trống.
- `Số comment` = số dòng `ticket_comments` của key (non-bot, mọi ngày, kể cả body rỗng — cùng cách `compute_difficulty` đếm).
- `Comment blocker/major` = số dòng `ticket_comments` của key có `label` ∈ {`blocker`, `major`}.
- `Số PR liên kết` = số dòng `links` với `ticket_key` = key (mọi ngày).

### Sheet 2 — `2 Ticket theo tháng` (Table2TicketByMonth)

Ticket active theo từng tháng trong cửa sổ xu hướng của báo cáo.

Header: `Tháng`, `Key`, `Tiêu đề`, `Status`, `Đóng lúc (UTC)`, `Số comment trong tháng`, `Số PR trong tháng`.

- Các tháng = `[t["month"] for t in report["trend"]]` (cũ → mới; mặc định 6 tháng; lấy theo report, không hardcode).
- Với mỗi tháng M (khoảng `[đầu tháng, đầu tháng sau)` UTC), một ticket trong `frames["tickets"]` là **active** trong M nếu thỏa ít nhất một điều kiện:
  - key thuộc `month_keys_by_month[M]` (CSV tháng ∪ key từ PR hoạt động tháng đó); hoặc
  - ticket `created` trong M; hoặc
  - ticket `closed` trong M; hoặc
  - có ít nhất một comment ticket (`ticket_comments`) của key với `created` trong M; hoặc
  - có ít nhất một PR liên kết (`links` nối với `prs` theo `pr_source`/`repo`/`number`) có `created` hoặc `merged_at` trong M.
- Mỗi cặp (tháng, ticket active) một dòng; sắp theo `Tháng` tăng dần rồi `Key` tăng dần.
- `Tháng`: chuỗi `YYYY-MM`. `Tiêu đề`, `Status`, `Đóng lúc (UTC)`: giá trị hiện tại của ticket (không phải snapshot tại tháng đó).
- `Số comment trong tháng` = số comment ticket của key có `created` trong M.
- `Số PR trong tháng` = số PR liên kết (distinct) có `created` hoặc `merged_at` trong M.
- Key chỉ có trong `month_keys_by_month` mà không có record ticket bị bỏ qua.

### Sheet 3 — `3 Nhật ký comment` (Table3CommentLog)

Nhật ký comment của các ticket trong danh sách tháng báo cáo.

Header: `Ticket key`, `Nguồn`, `Ngày giờ (UTC)`, `Nội dung`.

- Dòng: `frames["ticket_comments"]` (đã lọc bot) có `ticket_key` thuộc `report["month_keys"]`, **mọi ngày** (không lọc theo ngày comment) — nhật ký đầy đủ của các ticket đó.
- `Nguồn` = `source` (`backlog` / `jira`); gồm cả hai nguồn, manager lọc cột `Nguồn` nếu cần.
- Body rỗng vẫn giữ dòng, `Nội dung` trống.
- Sắp theo `Ticket key` rồi `Ngày giờ (UTC)` tăng dần.

### Sheet 4 — `4 PR x Ticket` (Table4PRTicket)

PR hoạt động trong tháng và ticket liên kết, mỗi dòng một cặp PR × ticket.

Header: `Nguồn`, `Repo`, `Số PR`, `Tiêu đề`, `Trạng thái`, `Tạo lúc (UTC)`, `Merge lúc (UTC)`, `Ticket key`, `Ticket tiêu đề`, `Ticket status`.

- Dòng: `frames["prs"]` có `created` hoặc `merged_at` trong khoảng tháng báo cáo `[start, end)` UTC (cùng định nghĩa với PR metrics và bảng chi tiết HTML).
- Với mỗi PR: lấy `ticket_keys` (list đã tách bởi `attach_ticket_keys`, sorted unique; rỗng nếu không có).
  - Không có key → 1 dòng với 3 cột ticket để trống.
  - Có key → mỗi key một dòng, các cột PR lặp lại.
- `Ticket tiêu đề` / `Ticket status`: tra `frames["tickets"]` theo key; không có record → trống.
- `Trạng thái`: `prs.state` gốc (github: `open`/`closed`; azure: `open`/`merged`/`closed`); `Merge lúc (UTC)` trống nếu chưa merge.
- Sắp theo `Nguồn`, `Repo`, `Số PR`, `Ticket key` tăng dần.

### Sheet 5 — `5 Comment` (Table5Comments)

Danh sách comment có nội dung trong tháng (PR + ticket).

Header: `Nguồn`, `Loại`, `Nơi`, `Ngày giờ (UTC)`, `Nhãn nội dung`, `Phase`, `Nội dung`.

- Dòng: gộp `frames["pr_comments"]` và `frames["ticket_comments"]` có `created` trong khoảng tháng báo cáo và `label` không rỗng (`label.notna()` — tức body có chữ; comment rỗng/emoji như review summary rỗng bị loại). Đây đúng là tập comment được đếm ở Sheet 6.
- `Nguồn` = `source` (`github`/`azure`/`backlog`/`jira`).
- `Loại`: PR comment = `kind` (`review_comment`/`review_summary`/`issue_comment`); ticket comment = `ticket_comment`.
- `Nơi`: PR = `<repo>#<pr_number>`; ticket = `ticket_key`.
- `Nhãn nội dung` = `label`; `Phase` = `phase`; `Nội dung` = `body`.
- Sắp theo `Ngày giờ (UTC)` giảm dần (mới nhất trước), tie-break `Nguồn`, `Nơi`, `Loại` tăng dần.

### Sheet 6 — `6 Phân loại comment` (Table6CommentClass)

Bảng chéo nhãn nội dung × phase cho tập comment của Sheet 5.

Header: `Nhãn nội dung`, `investigation`, `estimation`, `design`, `implementation`, `test`, `release`, `unknown`, `Tổng`.

- Hàng: 7 nhãn theo thứ tự `LABELS` (`blocker`, `major`, `minor`, `nit`, `question`, `praise`, `unclassified`), rồi hàng cuối `Tổng`.
- Giá trị: số comment trong tháng (tập Sheet 5) theo từng cặp (label, phase); cột `Tổng` = tổng hàng; hàng `Tổng` = tổng cột; ô góc `Tổng` = tổng tất cả. Tất cả là số nguyên ghi sẵn.
- Không có comment: vẫn có header, 7 hàng toàn 0 và hàng `Tổng` toàn 0.
- `unclassified` (nhãn nội dung không khớp keyword) và `unknown` (phase không khớp keyword) là hai khái niệm độc lập.

### An toàn dữ liệu và định dạng ô

- **Chặn formula injection**: openpyxl coi chuỗi bắt đầu bằng `=` là công thức. Mọi chuỗi bắt đầu bằng một trong `CSV_FORMULA_PREFIXES` (`=`, `+`, `-`, `@`, `\t`, `\r`, tái dùng hằng từ `metrics/normalize.py`) phải được ghi dưới dạng text (ví dụ đặt giá trị rồi ép `cell.data_type = "s"`), để workbook lưu là string, không phải formula. Test mở lại workbook (`data_only=False`) xác nhận `data_type == "s"` và giá trị giữ nguyên.
- **Ký tự không hợp lệ**: loại ký tự điều khiển không cho phép trong XML (`openpyxl.cell.cell.ILLEGAL_CHARACTERS_RE`) trước khi ghi; cắt chuỗi quá 32767 ký tự (giới hạn ô Excel); giữ newline (wrap text).
- **Kiểu dữ liệu**: đổi numpy/pandas scalar về kiểu Python; `pd.Timestamp` → `datetime.datetime` naive UTC (`tz_convert("UTC").tz_localize(None).to_pydatetime()`); `NaN`/`NaT`/`pd.NA` → `None`.
- **Format**: header in đậm + nền nhạt; wrap text và căn trên cho cột dài (`Tiêu đề`, `Nội dung`); freeze hàng 1; độ rộng cột tính từ nội dung có giới hạn trên (ví dụ body ≤ 80, title ≤ 60, cột ngắn ≤ 40, tối thiểu 10–12).

### Demo data

`make_demo_data.py`: thêm vào `COMMENT_POOL` vài body tiếng Nhật + tiếng Anh chứa keyword phase (ví dụ `調査結果を共有します`, `見積を更新しました`, `design doc updated`, `実装しました`, `test passed`, `ready for release`, và một câu không có keyword phase) để demo Excel có dữ liệu ở nhiều phase lẫn `unknown`, đồng thời vẫn phủ đủ 7 nhãn nội dung.

## Thay đổi file

- `metrics/classify.py`: `PHASES`, `PHASE_UNKNOWN`, `PHASE_KEYWORDS`, `classify_phase`; `filter_comments` thêm cột `phase`.
- `metrics/excel_report.py` (mới): dựng 6 bảng + ghi workbook openpyxl; `write_excel_report`.
- `metrics/report.py`: trả thêm `month_keys_by_month` và `links` trong `build_team_report`.
- `report.py`: gọi `write_excel_report`, in `Excel: <path>`, cập nhật mô tả CLI.
- `requirements.txt`: thêm `openpyxl`.
- `make_demo_data.py`: bổ sung comment có keyword phase vào `COMMENT_POOL`.
- `README.md`, `CLAUDE.md`: mô tả output Excel, 6 sheet, phân loại phase; bỏ ghi chú cũ "tạo Excel riêng từ CSV".
- Tests: `tests/test_excel_report.py` (mới), `tests/test_classify.py`, `tests/test_report.py`, `tests/test_report_cli.py`, `tests/test_demo_data.py`.

## Test plan

- `tests/test_classify.py`:
  - `classify_phase` khớp đủ 6 phase với keyword Nhật + Anh; không khớp → `unknown`; rỗng/emoji → `None`.
  - Ưu tiên: body chứa keyword của 2 phase → phase đứng trước trong `PHASES`.
  - `filter_comments` có cột `phase`; comment rỗng có `label=None`, `phase=None`; phase độc lập với nhãn nội dung.
- `tests/test_excel_report.py` (dùng fixture kiểu `tests/test_report.py::_report` + raw như `test_html_report.py`):
  - Ghi file đúng `<out>/<team>-<month>.xlsx`, tạo thư mục lồng nhau, hỗ trợ `filename`; workbook có đúng 6 sheet đúng thứ tự.
  - Mỗi sheet: header đúng danh sách; có Excel Table phủ header + dữ liệu (trừ sheet rỗng); freeze `A2`; không có header tác giả/assignee/reporter.
  - Sheet 1: chỉ ticket trong `month_keys` tháng báo cáo; đúng `Số comment`, `Comment blocker/major`, `Số PR liên kết`, `Lead time`, `Độ khó`, `Điểm độ khó`.
  - Sheet 2: ticket active đúng theo từng tiêu chí (danh sách tháng, created/closed, comment, PR mở/merge) qua nhiều tháng; tháng không active không có dòng; đúng số đếm trong tháng.
  - Sheet 3: comment của ticket tháng báo cáo (cả backlog + jira, cả comment ngày khác), sắp theo key rồi thời gian, body rỗng giữ dòng.
  - Sheet 4: PR 2 ticket → 2 dòng; PR không ticket → 1 dòng phần ticket trống; PR ngoài tháng bị loại; tra đúng ticket title/status.
  - Sheet 5: chỉ comment trong tháng có nhãn; loại body rỗng; đúng `Nguồn`/`Loại`/`Nơi`/phase.
  - Sheet 6: số khớp Sheet 5; tổng hàng/cột/tổng tất cả; hàng đúng thứ tự `LABELS`; cột đúng `PHASES` + `unknown`.
  - An toàn: body/title bắt đầu bằng `=`, `+`, `-`, `@` lưu dạng text (không phải formula), giá trị giữ nguyên; `<script>` lưu nguyên text; ký tự điều khiển bị loại; chuỗi > 32767 bị cắt; giá trị thiếu là ô trống, không có `"None"`/`"nan"`.
  - Thời gian: ô là datetime naive UTC đúng giá trị; header có `(UTC)`.
  - Report rỗng/no data: vẫn sinh workbook hợp lệ, đủ 6 sheet, header; Sheet 6 toàn 0; không lỗi.
- `tests/test_report.py`: `build_team_report` trả `month_keys_by_month` và `links`; frame comment có `phase`.
- `tests/test_report_cli.py`: có `team-a-2026-01.xlsx`, stdout chứa đường dẫn.
- `tests/test_demo_data.py`: ghi thêm Excel cho từng team/tháng, mở lại bằng openpyxl, không lỗi; demo có nhiều phase (kể cả `unknown`).
- Chạy full suite `.venv/Scripts/python -m pytest -q`; regen demo report bằng lệnh trong CLAUDE.md và kiểm tra file xlsx sinh ra.

## Phần để builder tự quyết

- Màu/font header, style Excel Table, chi tiết tính độ rộng cột, wrap cột nào, chiều cao dòng.
- Cách tách hàm dựng bảng và hàm ghi workbook trong `metrics/excel_report.py`.
- Cách cụ thể ép kiểu text cho ô bắt đầu bằng dấu công thức (miễn test xác nhận load lại không phải formula).
- Thứ tự khởi tạo sheet/table và helper nội bộ.
