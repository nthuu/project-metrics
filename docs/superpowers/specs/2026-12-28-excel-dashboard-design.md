# Design: Sheet dashboard chart đầu tiên trong báo cáo Excel

Ngày: 2026-12-28

## Ý định và lý do

Manager đọc file Excel `reports/<team>-<suffix>.xlsx` nhưng hiện chỉ có 6 sheet bảng số
liệu: không có chart, không có bảng tổng hợp theo tháng cho comment, và comment lặp lại
chỉ được tính gộp cả kỳ (trong HTML). Muốn nắm nhanh tình hình team qua từng tháng, manager
phải tự pivot các sheet chi tiết.

Yêu cầu: thêm **sheet đầu tiên** chứa các chart theo tháng để thấy (1) performance của
team qua từng tháng, (2) số comment blocker và major từng tháng, (3) số comment lặp lại
cùng vấn đề theo từng tháng; được phép bỏ bớt sheet nếu dữ liệu trùng lặp/dư thừa.

## Mục tiêu

- Sheet đầu tiên **`1 Tổng quan`** trong file Excel: 5 chart Excel native theo tháng, bảng
  số liệu theo tháng (nguồn dữ liệu của chart, hiển thị số chính xác), và bảng top comment
  lặp lại × từng tháng.
- `report.py` vẫn sinh cùng tên file/suffix như hiện tại; không thêm dependency mới
  (dùng `openpyxl` đã có).
- Bổ sung dữ liệu comment lặp lại theo tháng ở tầng report (`repeated_by_month`) để Excel
  chỉ đọc từ `report`, không tự đọc lại raw/CSV.
- Bỏ sheet **`3 Nhật ký comment`** vì dữ liệu nằm trọn trong sheet `5 Comment` (bản 5 có
  thêm nhãn nội dung + phase). Các sheet còn lại đổi số thứ tự cho liền mạch.

## Không nằm trong phạm vi (non-goals)

- Không thay đổi HTML report, không đổi `report["repeated"]` (vẫn scope theo kỳ báo cáo
  như hiện tại), không đổi cách tính metric hiện có, không đổi fetch/raw schema.
- Không thêm cột dữ liệu người (author/assignee/reporter) ở bất kỳ ô/chart/sheet nào.
- Không thêm sheet dữ liệu ẩn hay sheet phụ mới; dữ liệu nguồn của chart nằm ngay trên
  sheet `1 Tổng quan`.
- Không dùng công thức Excel trong workbook (mọi giá trị tính sẵn trong Python).

## Anti-goals

- Text từ API (kể cả nội dung comment lặp lại) chạy thành công thức khi mở Excel, hoặc
  làm hỏng file.
- Chart không khớp bảng số liệu (số trên chart và bảng phải cùng một nguồn dữ liệu).
- File rỗng/no data hoặc chỉ có 1 tháng làm crash khi sinh workbook.

## Ràng buộc

- Không dùng LLM/API ngoài, không thêm dependency (`openpyxl` hiện có đủ `BarChart`,
  `LineChart`, combo chart, `Reference`).
- Tên sheet ≤ 31 ký tự, không chứa `[]:*?/\`; tên Excel Table (`displayName`) ASCII duy
  nhất trong workbook; header bảng không rỗng và không trùng trong cùng bảng.
- Mọi timestamp trong workbook vẫn là naive UTC; chart dùng trục tháng dạng chuỗi
  `YYYY-MM`. `1 Tổng quan` không chứa timestamp thô nên không cần cột `(UTC)`.
- Giá trị thiếu (`None`, `NaN`) trong bảng tóm tắt là ô trống; số đếm là `int`; tỷ lệ lưu
  dạng phân số float (0..1) với number format `0.0%` (cột tỷ lệ) để chart/percent axis
  hiển thị đúng; median/trung bình giữ giá trị `report` đã làm tròn.

## Phương án đã cân nhắc

1. **Chart Excel native bằng openpyxl + bảng số liệu hiển thị trên sheet `1 Tổng quan`
   (đã chọn)** — không thêm dependency, chart đọc trực tiếp ô trong workbook nên luôn khớp
   bảng số liệu, manager xem/sửa được trong Excel, bảng số liệu vừa là nguồn chart vừa là
   số liệu chính xác. Đánh đổi: khả năng tạo kiểu/trang trí chart hạn chế hơn ảnh vẽ sẵn,
   nhưng đủ rõ ràng cho dashboard theo tháng.
2. **Ảnh PNG/vector vẽ bằng matplotlib nhúng vào sheet** — đẹp và kiểm soát layout tuyệt
   đối hơn, nhưng thêm dependency (`matplotlib`), chart tĩnh không tương tác, không sửa
   được trong Excel, phải quản lý dữ liệu ẩn/trùng lặp. Không chọn.
3. **Chỉ làm dashboard ở HTML** — đã có HTML report với chart SVG; manager đang dùng Excel
   và yêu cầu trực tiếp ở file Excel. Loại.

Về nơi đặt dữ liệu nguồn chart: chọn **bảng hiển thị ngay trên `1 Tổng quan`** thay vì
sheet ẩn riêng, vì (a) không tăng số sheet, (b) manager thấy số chính xác cạnh chart, (c)
không có dữ liệu trùng lặp ẩn khó kiểm tra.

## Quyết định thiết kế

### Cấu trúc workbook mới

Thứ tự sheet trong workbook (6 sheet, giữ nguyên tên cột/định dạng các bảng dữ liệu đã có):

| Thứ tự | Sheet | Excel Table | Ghi chú |
|---|---|---|---|
| 1 | `1 Tổng quan` | `Table1Monthly`, `Table1Repeated` | **Mới** — dashboard |
| 2 | `2 Ticket` | `Table2Ticket` | Trước là `1 Ticket` / `Table1Ticket` |
| 3 | `3 Ticket theo tháng` | `Table3TicketByMonth` | Trước là `2 Ticket theo tháng` / `Table2TicketByMonth` |
| 4 | `4 PR x Ticket` | `Table4PRTicket` | Giữ nguyên |
| 5 | `5 Comment` | `Table5Comments` | Giữ nguyên |
| 6 | `6 Phân loại comment` | `Table6CommentClass` | Giữ nguyên |

- Bỏ `3 Nhật ký comment` (`HEADERS_LOG`, `_comment_log_rows`) khỏi workbook và module.
  Mất phần duy nhất không có ở sheet 5: comment ticket nằm ngoài kỳ báo cáo hoặc body
  rỗng — chấp nhận vì báo cáo phục vụ theo kỳ và sheet 5 có nhãn + phase.
- Sheet `1 Tổng quan` không phải một bảng dữ liệu duy nhất; gồm tiêu đề, 5 chart, 2 bảng
  (mỗi bảng vẫn là Excel Table thật khi có dòng dữ liệu, giống quy tắc hiện có). Không
  đặt `freeze_panes` cố định che chart.

### Cửa sổ tháng của dashboard

- Dashboard luôn theo các tháng trong `report["trend"]` (cũ → mới), đúng bằng cửa sổ của
  sheet `3 Ticket theo tháng`:
  - báo cáo kỳ (`--from-month`/`--to-month`): các tháng trong kỳ;
  - báo cáo 1 tháng (`--month`): cửa sổ xu hướng `prev_months + 1` tháng (mặc định 6).
- Tiêu đề sheet ghi team + kỳ báo cáo (giống wording "Tháng YYYY-MM" / "Kỳ from – to"
  hiện có). Nếu cửa sổ tháng khác kỳ báo cáo (chế độ 1 tháng), thêm dòng chú thích
  "Cửa sổ xu hướng: <tháng đầu> – <tháng cuối> (N tháng)" ngay dưới tiêu đề.
- Hệ quả: ở chế độ 1 tháng, chart/`1 Tổng quan` phủ 6 tháng; sheet `6 Phân loại comment`
  vẫn chỉ tính comment trong kỳ báo cáo (giữ nguyên hành vi hiện tại).

### Sheet `1 Tổng quan`

Bố cục từ trên xuống, các chart ở nửa trên theo lưới 2 cột (hàng cuối có thể 1 chart):

1. Tiêu đề: `Tổng quan team <team> — <kỳ>` (+ dòng cửa sổ xu hướng nếu khác kỳ).
2. **5 chart Excel native** đọc từ bảng "Bảng số liệu theo tháng" ngay trên cùng sheet
   (series names = đúng header cột của bảng):
   - **Chart 1 — "Ticket theo tháng"**: cột `Ticket trong danh sách`, cột `Ticket đóng`,
     đường `Tỷ lệ hoàn thành` ở trục phụ (định dạng %). Trục chính "Ticket".
   - **Chart 2 — "PR theo tháng"**: cột `PR mở`, cột `PR merge`, đường
     `Merge PR trung vị (giờ)` ở trục phụ. Trục chính "PR", trục phụ "Giờ".
   - **Chart 3 — "Thời gian xử lý trung vị theo tháng"**: đường
     `Lead time ticket trung vị (ngày)` và đường
     `Ticket đến PR merge trung vị (ngày)`. Trục "Ngày".
   - **Chart 4 — "Comment blocker/major theo tháng"**: cột xếp chồng (stacked)
     `Comment blocker` + `Comment major`. Trục "Comment".
   - **Chart 5 — "Comment lặp lại theo tháng"**: cột `Comment lặp lại` + đường
     `Số nhóm lặp lại` (cùng trục đếm). Trục "Số lượng".
   - Cả 5 chart: trục X là cột `Tháng` của bảng tóm tắt; chú giải bật; title viết bằng
     tiếng Việt. Chart 1/2/5 là combo chart (bar + line), Chart 3 là line chart, Chart 4
     là stacked bar chart. Giá trị thiếu trong bảng là ô trống để line chart ngắt đoạn
     (không vẽ giá trị 0 giả).
3. **Bảng "Bảng số liệu theo tháng"** (Excel Table `Table1Monthly`, luôn có ít nhất 1 dòng
   vì `trend` luôn có tháng) — mỗi dòng một tháng trong cửa sổ tháng, đúng thứ tự trend:

   | # | Header | Nguồn / kiểu |
   |---|---|---|
   | A | `Tháng` | `t["month"]`, chuỗi `YYYY-MM` |
   | B | `Ticket trong danh sách` | `trend[].tickets.in_list`, int |
   | C | `Ticket đóng` | `trend[].tickets.closed_in_month`, int |
   | D | `Tỷ lệ hoàn thành` | `trend[].tickets.completion_rate`, float, format `0.0%` |
   | E | `Ticket đóng / người` | `trend[].tickets.closed_per_member`, float |
   | F | `PR mở` | `trend[].pr.opened`, int |
   | G | `PR merge` | `trend[].pr.merged`, int |
   | H | `PR merge / người` | `trend[].pr.merged_per_member`, float |
   | I | `Merge PR trung vị (giờ)` | `trend[].pr.median_merge_hours`, float |
   | J | `Review đầu tiên trung vị (giờ)` | `trend[].pr.median_first_review_hours`, float |
   | K | `Lead time ticket trung vị (ngày)` | `trend[].tickets.median_lead_days`, float |
   | L | `Ticket đến PR merge trung vị (ngày)` | `trend[].tickets.median_ticket_to_merge_days`, float |
   | M | `Comment blocker` | `trend[].comments.counts["blocker"]`, int |
   | N | `Comment major` | `trend[].comments.counts["major"]`, int |
   | O | `Tỷ lệ blocker/major` | `trend[].comments.blocker_major_ratio`, float, format `0.0%` |
   | P | `Tổng comment` | `trend[].comments.total`, int |
   | Q | `Comment lặp lại` | `repeated_by_month.by_month[ym].comment_count`, int |
   | R | `Số nhóm lặp lại` | `repeated_by_month.by_month[ym].group_count`, int |

   Thiếu/`None` → ô trống (trừ số đếm luôn có giá trị 0). Số đếm luôn có ô `0`, không
   trống.
4. **Bảng "Top 10 comment lặp lại theo tháng"** (Excel Table `Table1Repeated`; không có
   nhóm lặp lại → chỉ header + auto_filter, không tạo Table, cùng quy tắc sheet rỗng hiện
   có):
   - Header: `Nội dung`, `Nhãn nội dung`, `Tổng`, `Trên PR`, `Trên ticket`, rồi một cột
     cho mỗi tháng trong cửa sổ (header = chuỗi `YYYY-MM`, đúng thứ tự trend).
   - Dòng: từ `repeated_by_month["items"]` (tối đa 10 nhóm, đã sắp xếp giảm dần theo tổng
     số lần, hòa thì theo nội dung). Cột tháng ghi số lần xuất hiện của nhóm đó trong
     tháng, `0` nếu không có. Nội dung vẫn đi qua `_clean_value` + ép text chống formula.
   - Nếu tổng số nhóm lặp lại trong cửa sổ > 10 (`repeated_by_month["group_count"] > 10`),
     ghi chú ngay dưới bảng: "Chỉ hiển thị 10 nhóm lặp lại nhiều nhất; tổng số nhóm lặp
     lại trong từng tháng xem cột 'Số nhóm lặp lại'."

### Dữ liệu comment lặp lại theo tháng (`report["repeated_by_month"]`)

Thêm top-level key mới vào kết quả `build_team_report`; giữ nguyên mọi key cũ (kể cả
`report["repeated"]`).

- Cửa sổ: `months = [t["month"] for t in trend]` (liên tục, cũ → mới); khoảng thời gian
  `[đầu tháng đầu, đầu tháng sau tháng cuối)` UTC.
- Tập comment xét: comment có `label` khác rỗng (`label.notna()`, đã lọc bot/scope ở
  frames) trong `frames["pr_comments"]` + `frames["ticket_comments"]`, có `created` trong
  cửa sổ — cùng logic với `_repeated_comments` hiện có.
- Chuẩn hóa nhóm: `" ".join(str(body).split()).casefold()`; bỏ qua body rỗng; gom theo
  toàn bộ cửa sổ tháng (không gom riêng từng tháng). Nhóm "lặp lại" khi tổng số lần xuất
  hiện trong cửa sổ ≥ 2 (`min_count = 2`, giống `report["repeated"]`).
- Với mỗi tháng trong `months`:
  - `comment_count` = số lần xuất hiện trong tháng của các comment thuộc nhóm lặp lại;
  - `group_count` = số nhóm lặp lại khác nhau có ít nhất 1 lần xuất hiện trong tháng.
- `items`: top 10 nhóm lặp lại (cùng `limit = 10` với `_repeated_comments`), sắp theo
  `(-count, body.casefold())`; mỗi item:
  ```python
  {
      "body": str,             # nội dung đã chuẩn hóa khoảng trắng (như repeated hiện có)
      "label": str,            # nhãn của lần xuất hiện đầu tiên trong cửa sổ
      "count": int,            # tổng số lần trong cửa sổ
      "pr_count": int,         # số lần từ pr_comments
      "ticket_count": int,     # số lần từ ticket_comments
      "by_month": {ym: int, ...},  # đủ mọi ym trong months, 0 nếu không xuất hiện
  }
  ```
- Shape trả về:
  ```python
  "repeated_by_month": {
      "months": [...],
      "by_month": {ym: {"comment_count": int, "group_count": int}, ...},  # đủ mọi ym
      "items": [...],
      "comment_count": int,  # tổng số lần của mọi nhóm lặp lại trong cửa sổ
      "group_count": int,    # tổng số nhóm lặp lại trong cửa sổ (đủ mọi nhóm, không chỉ top 10)
      "min_count": 2,
  }
  ```
- Chỉ tiêu tổng (`comment_count`, `group_count` theo tháng) tính trên **tất cả** nhóm lặp
  lại, không chỉ top 10.
- Không đổi `_repeated_comments`/`report["repeated"]` (HTML giữ nguyên). Có thể tách helper
  dùng chung để tránh trùng logic chuẩn hóa/gom nhóm, miễn kết quả `repeated` cũ không đổi.
- `report.py` non-goal: không cần sửa CLI; Excel vẫn in `Excel: <path>`.

### An toàn dữ liệu và tương thích

- Mọi ô text mới (tiêu đề, nội dung comment lặp lại, ...) dùng chung `_clean_value` + quy
  tắc ép `data_type = "s"` khi bắt đầu bằng `CSV_FORMULA_PREFIXES`; cắt 32767 ký tự; loại
  ký tự điều khiển.
- Không có công thức (`<f>` / `data_type == "f"`) trong bất kỳ sheet/ô nào, kể cả
  chart title.
- Báo cáo rỗng/no data: vẫn sinh workbook hợp lệ đủ 6 sheet; `1 Tổng quan` có bảng tháng
  (các dòng theo trend, giá trị 0/trống), bảng lặp lại header-only + auto_filter; 5 chart
  vẫn được tạo và tham chiếu bảng tháng (dữ liệu 0/trống không crash).
- Tên Excel Table trên sheet 1 không trùng các Table của sheet khác; Table không đè lên
  chart anchor (chart anchor dùng ô nằm ngoài vùng Table, hiển thị trên vùng trống).
- `openpyxl` load lại workbook không lỗi; chart XML hiện diện trong `xl/charts/`.

## Thay đổi file

- `metrics/report.py`: thêm helper gom comment lặp lại theo cửa sổ + `repeated_by_month`;
  trả key `repeated_by_month` trong `build_team_report` (giữ nguyên các key cũ).
- `metrics/excel_report.py`:
  - bỏ `HEADERS_LOG`/`_comment_log_rows`;
  - thêm builder bảng tháng + bảng lặp lại, `_write_dashboard(wb, report)` tạo sheet
    `1 Tổng quan` với 5 chart;
  - đổi tên/đánh số sheet & table còn lại; giữ các rule sanitize/format hiện có.
- `tests/test_report.py`: test `repeated_by_month` (gom nhóm cả cửa sổ, lặp mỗi tháng 1 lần
  vẫn tính, lặp trong tháng, chuẩn hóa hoa/thường/khoảng trắng, bỏ bot/body rỗng/ngoài cửa
  sổ, top 10, by_month đủ tháng, `repeated` cũ không đổi).
- `tests/test_excel_report.py`: cập nhật danh sách sheet/table mới; test dashboard có đúng
  5 chart (kiểm tra `ws._charts` và/hoặc XML `xl/charts/chart*.xml`: loại chart, series
  name/ref đến cột bảng tháng), giá trị bảng tháng khớp `trend` + `repeated_by_month`, bảng
  top lặp lại khớp items, báo cáo rỗng vẫn đủ chart/bảng, sanitize formula injection ở
  nội dung lặp lại, không còn sheet `3 Nhật ký comment`, không có cột người.
- `tests/test_report_cli.py`: nếu đang assert tên sheet/file thì cập nhật; vẫn assert xlsx
  + stdout.
- `tests/test_demo_data.py`: chạy demo vẫn tạo được xlsx; mở lại không lỗi (chart native
  không làm hỏng file).
- `README.md`, `CLAUDE.md`: cập nhật mô tả 6 sheet Excel mới (dashboard + bỏ Nhật ký
  comment) và key `repeated_by_month`.

## Test plan

- Unit `metrics/report.py`:
  - cùng một nội dung xuất hiện 1 lần ở tháng 1 và 1 lần ở tháng 2 → 1 nhóm lặp lại,
    mỗi tháng `comment_count=1`, `group_count=1`; item `by_month` có cả hai tháng.
  - nội dung lặp 2 lần trong 1 tháng, không ở tháng khác → tháng đó `group_count=1`,
    `comment_count=2`; tháng khác `0`.
  - phân biệt hoa/thường + khoảng trắng thừa (`"Must  Fix"` = `"must fix"`), body rỗng,
    bot, comment ngoài cửa sổ bị loại đúng như `repeated`.
  - nhiều nhóm hơn 10 → `items` tối đa 10 theo count giảm dần; `by_month` vẫn tính đủ mọi
    nhóm.
  - `report["repeated"]` cũ giữ nguyên giá trị.
- Unit `metrics/excel_report.py`:
  - `wb.sheetnames == ["1 Tổng quan", "2 Ticket", "3 Ticket theo tháng", "4 PR x Ticket",
    "5 Comment", "6 Phân loại comment"]`; không có sheet Nhật ký comment.
  - bảng tháng có đúng 18 cột/header, đúng số dòng = số tháng trend, giá trị từng cột khớp
    `trend` + `repeated_by_month`; cột tỷ lệ có number format `0.0%`; giá trị thiếu là ô
    trống.
  - 5 chart được tạo trên `1 Tổng quan`; kiểm tra file xlsx giải nén có 5 chart XML / đủ
    bar+line, series name & reference đúng cột bảng tháng; chart combo có trục phụ.
  - bảng top lặp lại: header `Nội dung`, `Nhãn nội dung`, `Tổng`, `Trên PR`, `Trên ticket`
    + cột tháng; giá trị tháng đúng; quá 10 nhóm → chỉ 10 dòng + ghi chú; không có nhóm →
    header + auto_filter, không Table.
  - report rỗng: đủ 6 sheet, dashboard có 5 chart, bảng tháng có dòng, bảng lặp lại rỗng
    hợp lệ; không lỗi openpyxl.
  - formula injection ở nội dung comment lặp lại (`=cmd()`, `+1`, `-1`, `@sum`): data_type
    `"s"`; không có ô/chart nào là formula.
  - không có header chứa author/tác giả/assignee/reporter ở cả 6 sheet (kể cả header tháng
    động trong bảng lặp lại).
- Chạy full pytest; sinh lại demo (`make_demo_data.py` + report team-1) và xác nhận file
  xlsx mở lại được, có 6 sheet, 5 chart; kiểm tra trực quan bằng cách mở file (nếu có
  Excel/LibreOffice) hoặc soi XML chart/`ws._charts`.

## Phần để builder tự quyết

- Tọa độ ô cụ thể của tiêu đề, anchor 5 chart, heading và vị trí 2 bảng trên sheet 1;
  kích thước chart (cm), khoảng cách, chiều cao dòng/cột.
- Màu sắc palette cho chart (gợi ý: tham khảo bảng màu HTML — xanh dương cho series chính,
  đỏ cho blocker, cam cho major; đảm bảo tương phản), gridlines, legend vị trí, data
  labels, kiểu font và style header/title (thống nhất style workbook hiện có).
- Cách tách helper viết bảng tại offset / gắn chart; cách chọn dải ô cho Excel Table khi
  bảng không bắt đầu từ hàng 1; chi tiết `display_blanks` cho line chart.
- Cách cụ thể refactor phần gom nhóm comment lặp lại dùng chung với `_repeated_comments`.
- Cách test chart (đọc `ws._charts` so với giải nén XML) miễn xác nhận đủ 5 chart, loại
  chart, series name và range.
