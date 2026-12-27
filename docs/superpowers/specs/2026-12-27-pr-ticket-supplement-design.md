# Bổ sung ticket từ PR vào fetch và báo cáo tháng

## Intent

PR hoạt động trong tháng có thể nhắc tới ticket ID không nằm trong `teams/<team>/tickets-YYYY-MM.csv` (ticket tháng trước, ticket team khác, hoặc quên thêm vào CSV). Hiện các ticket đó không được fetch bổ sung và bị loại khỏi báo cáo tháng. Thiết kế này lấy ticket + comment bổ sung từ Backlog/Jira và tính nó **như ticket của tháng đó** (đúng lựa chọn 3).

## Goals

- `fetch.py` tự trích ticket key từ PR trong khoảng `--from..--to` (title, description, branch) và fetch bổ sung các ticket đó từ Backlog/Jira (kèm comment) dù key không có trong CSV tháng.
- `build_team_report` cộng các key này vào danh sách ticket của tháng tương ứng: `in_list`, `completion_rate`, độ khó, comment ticket, type/status, detail table, v.v.
- Không đổi rule nhận diện key: `metrics.join.extract_ticket_keys` với project prefix của các team được chọn.

## Non-goals

- Không đổi CSV tháng (file cố định do người dùng quản lý).
- Không thêm nguồn ticket mới; không đổi logic chấm điểm/classify.
- Không fetch ticket từ PR không hoạt động trong tháng.

## Decisions

1. **PR "hoạt động trong tháng"** = `created` hoặc `merged_at` nằm trong `[đầu tháng, đầu tháng sau)` — cùng định nghĩa đang dùng cho PR metrics và bảng chi tiết PR trong HTML (`_pr_metrics` / `html_report`). PR chỉ có comment/đóng mà không merge không tính.
2. **Danh sách ticket tháng** = key trong CSV tháng ∪ key gắn với PR hoạt động trong tháng (đã dedupe, uppercase).
3. **Hệ quả mẫu số**: ticket bổ sung vào `in_list` như ticket CSV. Nếu ticket đã đóng trước tháng thì vẫn nằm trong mẫu số nhưng không tính `closed_in_month` (giống ticket CSV bị đóng trước tháng).
4. **Fetch**:
   - Chạy các nguồn PR (`azure`, `github`) trước nguồn ticket (`backlog`, `jira`) bất kể thứ tự `--sources`; chỉ fetch nguồn được yêu cầu.
   - Key trích từ PR (chỉ PR hoạt động trong `--from..--to`) được thêm vào tập `ticket_keys` chung gửi cho `fetch_backlog`/`fetch_jira`; ticket source nào có project prefix khớp thì tự nhận qua vòng lặp key sẵn có (404/không tồn tại bỏ qua như hiện tại).
   - Chỉ fetch bổ sung khi có ít nhất một nguồn ticket được chọn; nếu chỉ fetch PR thì không đổi hành vi.
   - `--team` vẫn giới hạn team → project prefix và ticket CSV theo team được chọn.
5. **Report**:
   - `build_team_report`: `attach_ticket_keys(prs, project_keys)` chạy trước khi tính `month_keys`; với từng tháng trong cửa sổ trend, thêm key gắn với PR có `created` hoặc `merged_at` trong tháng vào `month_keys[ym]`; `all_month_keys` là hợp các tháng.
   - `report["month_keys"]` trả bản đã bổ sung để HTML detail table lọc đúng.
   - Ticket/comments bổ sung đi qua đúng pipeline hiện có (scope → filter_comments → difficulty → metrics).
6. **Không có ticket trong raw** (fetch lỗi / project không khớp prefix): key vẫn nằm trong danh sách tháng nhưng ticket không có record; xử lý như CSV key bị thiếu record — không crash.

## Thay đổi file

- `fetch.py`: helper trích key từ PR active; `main` đổi thứ tự fetch PR trước ticket, truyền key bổ sung.
- `metrics/report.py`: helper key bổ sung theo tháng; reorder `attach_ticket_keys`; mở rộng `month_keys`; `report["month_keys"]` theo tháng hiện tại.
- Tests: `tests/test_fetch.py` (fetch bổ sung key từ PR, đơn giản+đảm bảo thứ tự sources), `tests/test_report.py` (mẫu số + chi tiết + comment/difficulty ticket bổ sung), cập nhật test hiện có nếu fixture có PR key ngoài CSV.
- Docs: README + CLAUDE.md cập nhật định nghĩa phạm vi ticket tháng.

## Test plan

- `fetch.py --sources jira,github` với fake GitHub PR title `J-9 fix` (J trong `jira.projects`) → `fetch_jira` nhận `ticket_keys` có `J-9`; key từ PR tạo trước `--from` và không merge trong khoảng không được thêm.
- `build_team_report`: CSV tháng có `J-1`, PR mở trong tháng có title `J-2`, raw jira có `J-1` (closed) + `J-2` (open) → `in_list == 2`, `completion_rate == 0.5`, detail `month_keys == {"J-1", "J-2"}`, ticket `J-2` xuất hiện trong frames/detail.
- PR key trùng CSV → dedupe, không tăng `in_list`.
- Trend: PR active tháng trước với key ngoài CSV tháng đó → key vào tháng đó, không lọt sang tháng hiện tại.
