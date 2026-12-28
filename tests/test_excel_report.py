import datetime as dt
import zipfile

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
from openpyxl.utils.cell import range_boundaries

from metrics.excel_report import write_excel_report
from tests.test_report import _report

HEADERS_TICKET = [
    "Key", "Nguồn", "Loại", "Tiêu đề", "Status", "Priority", "Points",
    "Tạo lúc (UTC)", "Cập nhật lúc (UTC)", "Đóng lúc (UTC)", "Lead time (ngày)",
    "Độ khó", "Điểm độ khó", "Số comment", "Comment blocker/major", "Số PR liên kết",
]
HEADERS_MONTHLY = [
    "Tháng", "Ticket trong danh sách", "Ticket đóng", "Tỷ lệ hoàn thành",
    "Ticket đóng / người", "PR mở", "PR merge", "PR merge / người",
    "Merge PR trung vị (giờ)", "Review đầu tiên trung vị (giờ)",
    "Lead time ticket trung vị (ngày)", "Ticket đến PR merge trung vị (ngày)",
    "Comment blocker", "Comment major", "Tỷ lệ blocker/major", "Tổng comment",
    "Comment lặp lại", "Số nhóm lặp lại",
]
HEADERS_REPEATED_BASE = ["Nội dung", "Nhãn nội dung", "Tổng", "Trên PR", "Trên ticket"]
SHEET_NAMES = [
    "1 Tổng quan", "2 Ticket", "3 Ticket theo tháng", "4 PR x Ticket",
    "5 Comment", "6 Phân loại comment",
]


def _headers(ws):
    return [c.value for c in ws[1]]


def _rows(ws):
    return [[c.value for c in row] for row in ws.iter_rows(min_row=2)]


def _table_contents(ws, table_name):
    min_col, min_row, max_col, max_row = range_boundaries(ws.tables[table_name].ref)
    headers = [ws.cell(min_row, c).value for c in range(min_col, max_col + 1)]
    rows = [[ws.cell(r, c).value for c in range(min_col, max_col + 1)]
            for r in range(min_row + 1, max_row + 1)]
    return headers, rows


def _find_row(ws, values):
    for idx, row in enumerate(ws.iter_rows(values_only=True), start=1):
        if list(row[:len(values)]) == list(values):
            return idx
    return None


def _sheet1_report(tmp_path, title="Fix login"):
    github = {
        "prs": [{
            "source": "github", "repo": "o/r", "number": 1, "title": "J-1 fix",
            "description": "", "branch": "j-1", "author": "alice", "state": "closed",
            "created": "2026-01-02T00:00:00Z", "merged_at": "2026-01-02T12:00:00Z",
            "closed_at": "2026-01-02T12:00:00Z", "reviewers": [],
            "files_changed": 2, "additions": 10, "deletions": 20, "commits_count": 1,
        }],
        "pr_comments": [],
    }
    jira = {
        "tickets": [
            {"source": "jira", "key": "J-1", "project": "J", "title": title,
             "status": "Done", "status_category": "done", "type": "Story",
             "priority": "High", "points": 3,
             "created": "2026-01-01T00:00:00Z", "updated": "2026-01-03T00:00:00Z",
             "closed": "2026-01-03T00:00:00Z", "assignee": "alice",
             "reporter": "bob", "labels": []},
            {"source": "jira", "key": "J-2", "project": "J", "title": "Open bug",
             "status": "Open", "status_category": "open", "type": "Bug",
             "priority": "Low", "points": None,
             "created": "2025-12-20T00:00:00Z", "updated": "2025-12-20T00:00:00Z",
             "closed": None, "assignee": "alice", "reporter": "bob", "labels": []},
        ],
        "ticket_comments": [
            {"source": "jira", "ticket_key": "J-1", "author": "alice",
             "created": "2026-01-02T00:00:00Z", "body": "must fix"},
            {"source": "jira", "ticket_key": "J-1", "author": "bob",
             "created": "2026-01-02T01:00:00Z", "body": "LGTM"},
            {"source": "jira", "ticket_key": "J-1", "author": "bob",
             "created": "2026-01-02T02:00:00Z", "body": ""},
            {"source": "jira", "ticket_key": "J-2", "author": "bob",
             "created": "2026-01-05T00:00:00Z", "body": "バグです"},
        ],
    }
    return _report(
        tmp_path, months={"2026-01": ["J-1", "J-2"]}, github=github, jira=jira,
    )


def test_write_excel_report_sheet1_tickets(tmp_path):
    rep = _sheet1_report(tmp_path)
    path = write_excel_report(rep, tmp_path / "reports")
    assert path == tmp_path / "reports" / "t-2026-01.xlsx"

    wb = load_workbook(path)
    assert wb.sheetnames == SHEET_NAMES
    ws = wb["2 Ticket"]
    assert _headers(ws) == HEADERS_TICKET
    assert _rows(ws) == [
        ["J-1", "jira", "Story", "Fix login", "Done", "High", 3,
         dt.datetime(2026, 1, 1, 0, 0), dt.datetime(2026, 1, 3, 0, 0),
         dt.datetime(2026, 1, 3, 0, 0), 2.0, "medium", 5.29, 3, 1, 1],
        ["J-2", "jira", "Bug", "Open bug", "Open", "Low", None,
         dt.datetime(2025, 12, 20, 0, 0), dt.datetime(2025, 12, 20, 0, 0),
         None, None, "low", 0.5, 1, 1, 0],
    ]
    assert "Table2Ticket" in ws.tables
    assert ws.tables["Table2Ticket"].ref == "A1:P3"
    assert ws.freeze_panes == "A2"


def test_write_excel_report_path_and_empty_sheet(tmp_path):
    rep = _report(tmp_path, months={"2026-01": []})
    path = write_excel_report(rep, tmp_path / "nested" / "out", filename="custom.xlsx")
    assert path == tmp_path / "nested" / "out" / "custom.xlsx"
    wb = load_workbook(path)
    ws = wb["2 Ticket"]
    assert _headers(ws) == HEADERS_TICKET
    assert ws.max_row == 1
    assert len(ws.tables) == 0
    assert ws.auto_filter.ref == "A1:P1"


def test_sheet1_formula_like_title_is_text(tmp_path):
    rep = _sheet1_report(tmp_path, title="=cmd()")
    wb = load_workbook(write_excel_report(rep, tmp_path / "reports"))
    ws = wb["2 Ticket"]
    cell = ws.cell(row=2, column=4)
    assert cell.value == "=cmd()"
    assert cell.data_type == "s"
    assert all(c.data_type != "f" for row in ws.iter_rows() for c in row)


HEADERS_ACTIVE = [
    "Tháng", "Key", "Tiêu đề", "Status", "Đóng lúc (UTC)",
    "Số comment trong tháng", "Số PR trong tháng",
]


def test_sheet2_active_tickets_by_month(tmp_path):
    github = {
        "prs": [{
            "source": "github", "repo": "o/r", "number": 1, "title": "J-1 fix",
            "description": "", "branch": "j-1", "author": "alice", "state": "closed",
            "created": "2026-01-02T00:00:00Z", "merged_at": "2026-01-02T12:00:00Z",
            "closed_at": "2026-01-02T12:00:00Z", "reviewers": [],
        }],
        "pr_comments": [],
    }
    tickets = [
        ("J-1", "Carry over", "Done", "done", "2025-12-20T00:00:00Z", "2026-01-03T00:00:00Z"),
        ("J-2", "Dec only", "Done", "done", "2025-12-10T00:00:00Z", "2025-12-20T00:00:00Z"),
        ("J-3", "Jan new", "Open", "open", "2026-01-05T00:00:00Z", None),
        ("J-4", "Comment active", "Open", "open", "2025-11-25T00:00:00Z", None),
    ]
    comments = [
        ("J-1", "2025-12-25T00:00:00Z", "looks good"),
        ("J-1", "2026-01-02T01:00:00Z", "must fix"),
        ("J-2", "2025-12-15T00:00:00Z", "minor"),
        ("J-3", "2026-01-05T00:00:00Z", "bug"),
        ("J-4", "2026-01-10T00:00:00Z", "test"),
    ]
    jira = {
        "tickets": [{
            "source": "jira", "key": key, "project": "J", "title": title,
            "status": status, "status_category": category, "type": "Story",
            "created": created, "updated": closed or created, "closed": closed,
        } for key, title, status, category, created, closed in tickets],
        "ticket_comments": [{
            "source": "jira", "ticket_key": key, "author": "a",
            "created": created, "body": body,
        } for key, created, body in comments],
    }
    rep = _report(
        tmp_path, month="2026-01", prev_months=1,
        months={"2025-12": ["J-1", "J-2", "J-4"], "2026-01": ["J-3"]},
        github=github, jira=jira,
    )
    wb = load_workbook(write_excel_report(rep, tmp_path / "reports"))
    ws = wb["3 Ticket theo tháng"]
    assert _headers(ws) == HEADERS_ACTIVE
    assert _rows(ws) == [
        ["2025-12", "J-1", "Carry over", "Done", dt.datetime(2026, 1, 3), 1, 0],
        ["2025-12", "J-2", "Dec only", "Done", dt.datetime(2025, 12, 20), 1, 0],
        ["2025-12", "J-4", "Comment active", "Open", None, 0, 0],
        ["2026-01", "J-1", "Carry over", "Done", dt.datetime(2026, 1, 3), 1, 1],
        ["2026-01", "J-3", "Jan new", "Open", None, 1, 0],
        ["2026-01", "J-4", "Comment active", "Open", None, 1, 0],
    ]
    assert ws.tables["Table3TicketByMonth"].ref == "A1:G7"


HEADERS_PR = [
    "Nguồn", "Repo", "Số PR", "Tiêu đề", "Trạng thái", "Tạo lúc (UTC)",
    "Merge lúc (UTC)", "Ticket key", "Ticket tiêu đề", "Ticket status",
]


def test_sheet4_pr_ticket_pairs(tmp_path):
    github = {
        "prs": [
            {"source": "github", "repo": "o/r", "number": 1, "title": "Work J-1 J-2",
             "description": "", "branch": "work-j-1-j-2", "author": "alice",
             "state": "closed", "created": "2026-01-02T00:00:00Z",
             "merged_at": "2026-01-03T00:00:00Z", "closed_at": "2026-01-03T00:00:00Z"},
            {"source": "github", "repo": "o/r", "number": 2, "title": "Chore",
             "description": "", "branch": "chore", "author": "alice",
             "state": "open", "created": "2026-01-05T00:00:00Z", "merged_at": None},
            {"source": "github", "repo": "o/r", "number": 3, "title": "Late J-2",
             "description": "", "branch": "late-j-2", "author": "alice",
             "state": "closed", "created": "2025-12-20T00:00:00Z",
             "merged_at": "2026-01-04T00:00:00Z", "closed_at": "2026-01-04T00:00:00Z"},
            {"source": "github", "repo": "o/r", "number": 4, "title": "Ghost J-9",
             "description": "", "branch": "ghost-j-9", "author": "alice",
             "state": "open", "created": "2026-01-06T00:00:00Z", "merged_at": None},
        ],
        "pr_comments": [],
    }
    jira = {
        "tickets": [
            {"source": "jira", "key": "J-1", "project": "J", "title": "J-1 title",
             "status": "Done", "status_category": "done", "type": "Story",
             "created": "2025-12-20T00:00:00Z", "updated": "2026-01-03T00:00:00Z",
             "closed": "2026-01-03T00:00:00Z"},
            {"source": "jira", "key": "J-2", "project": "J", "title": "J-2 title",
             "status": "Open", "status_category": "open", "type": "Story",
             "created": "2025-12-20T00:00:00Z", "updated": "2026-01-05T00:00:00Z",
             "closed": None},
            {"source": "jira", "key": "J-0", "project": "J", "title": "Dec only",
             "status": "Open", "status_category": "open", "type": "Story",
             "created": "2025-12-01T00:00:00Z", "updated": "2025-12-01T00:00:00Z",
             "closed": None},
        ],
        "ticket_comments": [
            {"source": "jira", "ticket_key": "J-1", "author": "a",
             "created": "2025-12-28T00:00:00Z", "body": "調査結果を共有します"},
            {"source": "jira", "ticket_key": "J-1", "author": "a",
             "created": "2026-01-02T00:00:00Z", "body": "実装しました"},
            {"source": "jira", "ticket_key": "J-0", "author": "a",
             "created": "2026-01-04T00:00:00Z", "body": "test"},
            {"source": "jira", "ticket_key": "J-2", "author": "a",
             "created": "2026-01-05T00:00:00Z", "body": "LGTM"},
        ],
    }
    backlog = {
        "tickets": [{
            "source": "backlog", "key": "B-1", "project": "B", "title": "Backlog item",
            "status": "Open", "status_category": "open", "type": "Task",
            "created": "2026-01-03T00:00:00Z", "updated": "2026-01-03T00:00:00Z",
            "closed": None,
        }],
        "ticket_comments": [{
            "source": "backlog", "ticket_key": "B-1", "author": "a",
            "created": "2026-01-03T01:00:00Z", "body": "",
        }],
    }
    rep = _report(
        tmp_path, month="2026-01", prev_months=1,
        months={"2025-12": ["J-0"], "2026-01": ["J-1", "J-2", "B-1"]},
        github=github, jira=jira, backlog=backlog,
    )
    wb = load_workbook(write_excel_report(rep, tmp_path / "reports"))

    ws4 = wb["4 PR x Ticket"]
    assert _headers(ws4) == HEADERS_PR
    assert _rows(ws4) == [
        ["github", "o/r", 1, "Work J-1 J-2", "closed",
         dt.datetime(2026, 1, 2), dt.datetime(2026, 1, 3),
         "J-1", "J-1 title", "Done"],
        ["github", "o/r", 1, "Work J-1 J-2", "closed",
         dt.datetime(2026, 1, 2), dt.datetime(2026, 1, 3),
         "J-2", "J-2 title", "Open"],
        ["github", "o/r", 2, "Chore", "open",
         dt.datetime(2026, 1, 5), None, None, None, None],
        ["github", "o/r", 3, "Late J-2", "closed",
         dt.datetime(2025, 12, 20), dt.datetime(2026, 1, 4),
         "J-2", "J-2 title", "Open"],
        ["github", "o/r", 4, "Ghost J-9", "open",
         dt.datetime(2026, 1, 6), None, "J-9", None, None],
    ]
    assert ws4.tables["Table4PRTicket"].ref == "A1:J6"


from metrics.classify import LABELS

HEADERS_COMMENT = [
    "Nguồn", "Loại", "Nơi", "Ngày giờ (UTC)", "Nhãn nội dung", "Phase", "Nội dung",
]
HEADERS_CROSSTAB = [
    "Nhãn nội dung", "investigation", "estimation", "design", "implementation",
    "test", "release", "unknown", "Tổng",
]
ALL_HEADERS = {
    "2 Ticket": HEADERS_TICKET,
    "3 Ticket theo tháng": HEADERS_ACTIVE,
    "4 PR x Ticket": HEADERS_PR,
    "5 Comment": HEADERS_COMMENT,
    "6 Phân loại comment": HEADERS_CROSSTAB,
}


def test_sheet5_comments_and_sheet6_crosstab(tmp_path):
    github = {
        "prs": [{
            "source": "github", "repo": "o/r", "number": 1, "title": "J-1 work",
            "description": "", "branch": "j-1", "author": "alice", "state": "closed",
            "created": "2026-01-02T00:00:00Z", "merged_at": "2026-01-02T06:00:00Z",
        }],
        "pr_comments": [
            {"source": "github", "repo": "o/r", "pr_number": 1, "kind": "review_comment",
             "author": "bob", "created": "2026-01-02T02:00:00Z",
             "body": "must fix in design doc"},
            {"source": "github", "repo": "o/r", "pr_number": 1, "kind": "review_comment",
             "author": "bob", "created": "2026-01-02T03:00:00Z", "body": "LGTM"},
            {"source": "github", "repo": "o/r", "pr_number": 1, "kind": "review_summary",
             "author": "bob", "created": "2026-01-02T04:00:00Z", "body": ""},
            {"source": "github", "repo": "o/r", "pr_number": 1, "kind": "review_comment",
             "author": "bob", "created": "2025-12-31T23:00:00Z", "body": "bug test"},
        ],
    }
    tickets = [
        {"source": "jira", "key": "J-1", "project": "J", "title": "T1",
         "status": "Done", "status_category": "done", "type": "Story",
         "created": "2026-01-01T00:00:00Z", "updated": "2026-01-03T00:00:00Z",
         "closed": "2026-01-03T00:00:00Z"},
        {"source": "jira", "key": "J-2", "project": "J", "title": "T2",
         "status": "Open", "status_category": "open", "type": "Story",
         "created": "2026-01-01T00:00:00Z", "updated": "2026-01-01T00:00:00Z",
         "closed": None},
    ]
    comments = [
        ("J-1", "2026-01-04T00:00:00Z", "テストを実行しました"),
        ("J-1", "2026-01-05T00:00:00Z", "見積を更新しました"),
        ("J-1", "2026-01-05T01:00:00Z", "ありがとうございます"),
        ("J-1", "2026-01-07T00:00:00Z", "minor suggestion: design update"),
        ("J-2", "2026-01-06T00:00:00Z", "ready for release"),
        ("J-2", "2026-01-06T01:00:00Z", "調査結果を共有します"),
        ("J-2", "2026-01-06T02:00:00Z", "実装しました"),
    ]
    jira = {
        "tickets": tickets,
        "ticket_comments": [{
            "source": "jira", "ticket_key": key, "author": "a",
            "created": created, "body": body,
        } for key, created, body in comments],
    }
    rep = _report(tmp_path, months={"2026-01": ["J-1", "J-2"]}, github=github, jira=jira)
    wb = load_workbook(write_excel_report(rep, tmp_path / "reports"))
    assert wb.sheetnames == SHEET_NAMES

    ws5 = wb["5 Comment"]
    assert _headers(ws5) == HEADERS_COMMENT
    assert _rows(ws5) == [
        ["jira", "ticket_comment", "J-1", dt.datetime(2026, 1, 7),
         "minor", "design", "minor suggestion: design update"],
        ["jira", "ticket_comment", "J-2", dt.datetime(2026, 1, 6, 2),
         "unclassified", "implementation", "実装しました"],
        ["jira", "ticket_comment", "J-2", dt.datetime(2026, 1, 6, 1),
         "unclassified", "investigation", "調査結果を共有します"],
        ["jira", "ticket_comment", "J-2", dt.datetime(2026, 1, 6, 0),
         "unclassified", "release", "ready for release"],
        ["jira", "ticket_comment", "J-1", dt.datetime(2026, 1, 5, 1),
         "praise", "unknown", "ありがとうございます"],
        ["jira", "ticket_comment", "J-1", dt.datetime(2026, 1, 5, 0),
         "unclassified", "estimation", "見積を更新しました"],
        ["jira", "ticket_comment", "J-1", dt.datetime(2026, 1, 4, 0),
         "unclassified", "test", "テストを実行しました"],
        ["github", "review_comment", "o/r#1", dt.datetime(2026, 1, 2, 3),
         "praise", "unknown", "LGTM"],
        ["github", "review_comment", "o/r#1", dt.datetime(2026, 1, 2, 2),
         "blocker", "design", "must fix in design doc"],
    ]
    first_time = _rows(ws5)[0][3]
    assert isinstance(first_time, dt.datetime) and first_time.tzinfo is None
    assert ws5.tables["Table5Comments"].ref == "A1:G10"

    ws6 = wb["6 Phân loại comment"]
    assert _headers(ws6) == HEADERS_CROSSTAB
    assert _rows(ws6) == [
        ["blocker", 0, 0, 1, 0, 0, 0, 0, 1],
        ["major", 0, 0, 0, 0, 0, 0, 0, 0],
        ["minor", 0, 0, 1, 0, 0, 0, 0, 1],
        ["nit", 0, 0, 0, 0, 0, 0, 0, 0],
        ["question", 0, 0, 0, 0, 0, 0, 0, 0],
        ["praise", 0, 0, 0, 0, 0, 0, 2, 2],
        ["unclassified", 1, 1, 0, 1, 1, 1, 0, 5],
        ["Tổng", 1, 1, 2, 1, 1, 1, 2, 9],
    ]
    assert ws6.tables["Table6CommentClass"].ref == "A1:I9"


def test_workbook_sheets_empty_report_and_no_people_columns(tmp_path):
    rep = _report(tmp_path, months={"2026-01": []})
    wb = load_workbook(write_excel_report(rep, tmp_path / "reports"))
    assert wb.sheetnames == SHEET_NAMES
    for name in ("2 Ticket", "3 Ticket theo tháng", "4 PR x Ticket", "5 Comment"):
        ws = wb[name]
        assert _headers(ws) == ALL_HEADERS[name]
        assert ws.max_row == 1
        assert len(ws.tables) == 0
    ws6 = wb["6 Phân loại comment"]
    assert _headers(ws6) == HEADERS_CROSSTAB
    assert _rows(ws6) == [[label] + [0] * 8 for label in LABELS] + [["Tổng"] + [0] * 8]
    assert len(ws6.tables) == 0

    ws1 = wb["1 Tổng quan"]
    assert ws1["A1"].value == "Tổng quan team t — Tháng 2026-01"
    assert ws1["A2"].value == "Cửa sổ xu hướng: 2025-08 – 2026-01 (6 tháng)"
    monthly_headers, monthly_rows = _table_contents(ws1, "Table1Monthly")
    assert monthly_headers == HEADERS_MONTHLY
    assert len(monthly_rows) == 6
    assert [r[0] for r in monthly_rows] == [
        "2025-08", "2025-09", "2025-10", "2025-11", "2025-12", "2026-01",
    ]
    assert all(r[1] == 0 and r[2] == 0 and r[16] == 0 and r[17] == 0 for r in monthly_rows)
    trend_months = [r[0] for r in monthly_rows]
    repeated_headers = HEADERS_REPEATED_BASE + trend_months
    assert "Table1Repeated" not in ws1.tables
    hdr_row = _find_row(ws1, repeated_headers)
    assert hdr_row is not None
    assert ws1.auto_filter.ref == (
        f"A{hdr_row}:{get_column_letter(len(repeated_headers))}{hdr_row}"
    )
    all_header_lists = [HEADERS_MONTHLY, repeated_headers, *ALL_HEADERS.values()]
    for headers in all_header_lists:
        for header in headers:
            low = header.lower()
            assert not any(word in low for word in ("author", "tác giả", "assignee", "reporter"))


def test_untrusted_text_control_chars_and_cell_limits(tmp_path):
    long_body = "x" * 40000
    bodies = [
        "+1 please", "-1 please", "@sum please", "=1+1 check",
        "<script>alert(1)</script>", "bad\x00char", long_body,
    ]
    jira = {
        "tickets": [{
            "source": "jira", "key": "J-1", "project": "J", "title": "=cmd()",
            "status": "Open", "status_category": "open", "type": "Story",
            "created": "2026-01-01T00:00:00Z", "updated": "2026-01-01T00:00:00Z",
            "closed": None,
        }],
        "ticket_comments": [{
            "source": "jira", "ticket_key": "J-1", "author": "a",
            "created": f"2026-01-02T0{i}:00:00Z", "body": body,
        } for i, body in enumerate(bodies)],
    }
    rep = _report(tmp_path, months={"2026-01": ["J-1"]}, jira=jira)
    wb = load_workbook(write_excel_report(rep, tmp_path / "reports"))

    title_cell = wb["2 Ticket"].cell(row=2, column=4)
    assert title_cell.value == "=cmd()"
    assert title_cell.data_type == "s"

    ws5 = wb["5 Comment"]
    cells = [ws5.cell(row=r, column=7) for r in range(2, ws5.max_row + 1)]
    by_val = {c.value: c for c in cells}
    for prefix in ("+1 please", "-1 please", "@sum please", "=1+1 check"):
        assert by_val[prefix].data_type == "s"
    assert "<script>alert(1)</script>" in by_val
    assert "badchar" in by_val
    assert "x" * 32767 in by_val
    assert all(c.data_type != "f" for ws in wb.worksheets for row in ws.iter_rows() for c in row)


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
    assert [r[0] for r in _rows(wb["2 Ticket"])] == ["J-1", "J-2"]
    assert [r[:2] for r in _rows(wb["3 Ticket theo tháng"])] == [
        ["2026-01", "J-1"], ["2026-02", "J-2"],
    ]
    assert [r[7] for r in _rows(wb["4 PR x Ticket"])] == ["J-1", "J-2"]
    assert len(_rows(wb["5 Comment"])) == 4
    assert _rows(wb["6 Phân loại comment"])[-1][-1] == 4
    ws1 = wb["1 Tổng quan"]
    _, monthly_rows = _table_contents(ws1, "Table1Monthly")
    assert [r[0] for r in monthly_rows] == ["2026-01", "2026-02"]
    rep_headers = HEADERS_REPEATED_BASE + ["2026-01", "2026-02"]
    assert "Table1Repeated" not in ws1.tables
    assert _find_row(ws1, rep_headers) is not None


def _dashboard_report(tmp_path):
    github = {
        "prs": [
            {"source": "github", "repo": "o/r", "number": 1, "title": "J-1 fix",
             "branch": "j-1", "author": "alice", "state": "closed",
             "created": "2026-01-02T00:00:00Z", "merged_at": "2026-01-02T12:00:00Z",
             "closed_at": "2026-01-02T12:00:00Z"},
            {"source": "github", "repo": "o/r", "number": 2, "title": "J-2 fix",
             "branch": "j-2", "author": "alice", "state": "closed",
             "created": "2026-02-02T00:00:00Z", "merged_at": "2026-02-03T00:00:00Z",
             "closed_at": "2026-02-03T00:00:00Z"},
        ],
        "pr_comments": [
            {"source": "github", "repo": "o/r", "pr_number": 1, "kind": "review_comment",
             "author": "bob", "created": "2026-01-02T02:00:00Z", "body": "must fix"},
            {"source": "github", "repo": "o/r", "pr_number": 1, "kind": "review_comment",
             "author": "bob", "created": "2026-01-03T02:00:00Z", "body": "LGTM"},
            {"source": "github", "repo": "o/r", "pr_number": 1, "kind": "review_comment",
             "author": "bob", "created": "2026-01-04T02:00:00Z", "body": "LGTM"},
            {"source": "github", "repo": "o/r", "pr_number": 2, "kind": "review_comment",
             "author": "bob", "created": "2026-02-02T02:00:00Z", "body": "must fix"},
            {"source": "github", "repo": "o/r", "pr_number": 2, "kind": "review_comment",
             "author": "bob", "created": "2026-02-02T03:00:00Z", "body": "minor: rename"},
        ],
    }
    jira = {
        "tickets": [
            {"source": "jira", "key": "J-1", "project": "J", "title": "Fix login",
             "status": "Done", "status_category": "done", "type": "Story",
             "created": "2026-01-01T00:00:00Z", "updated": "2026-01-05T00:00:00Z",
             "closed": "2026-01-05T00:00:00Z"},
            {"source": "jira", "key": "J-2", "project": "J", "title": "Fix logout",
             "status": "Open", "status_category": "open", "type": "Story",
             "created": "2026-02-01T00:00:00Z", "updated": "2026-02-01T00:00:00Z",
             "closed": None},
        ],
        "ticket_comments": [
            {"source": "jira", "ticket_key": "J-1", "author": "a",
             "created": "2026-01-02T01:00:00Z", "body": "見積を更新しました"},
            {"source": "jira", "ticket_key": "J-2", "author": "a",
             "created": "2026-02-02T01:00:00Z", "body": "実装しました"},
        ],
    }
    return _report(
        tmp_path, month="2026-01", to_month="2026-02",
        months={"2026-01": ["J-1"], "2026-02": ["J-2"]},
        github=github, jira=jira,
    )


def test_sheet1_dashboard_monthly_summary_and_repeated_tables(tmp_path):
    rep = _dashboard_report(tmp_path)
    wb = load_workbook(write_excel_report(rep, tmp_path / "reports"))
    ws = wb["1 Tổng quan"]
    assert ws["A1"].value == "Tổng quan team t — Kỳ 2026-01 – 2026-02"
    assert ws["A2"].value in (None, "")
    headers, rows = _table_contents(ws, "Table1Monthly")
    assert headers == HEADERS_MONTHLY
    assert rows == [
        ["2026-01", 1, 1, 1.0, 1.0, 1, 1, 1.0, 12.0, 2.0, 4.0, 1.5, 1, 0, 0.25, 4, 3, 2],
        ["2026-02", 1, 0, 0.0, 0.0, 1, 1, 1.0, 24.0, 2.0, None, 2.0, 1, 0, 0.3333, 3, 1, 1],
    ]
    min_col, min_row, _, _ = range_boundaries(ws.tables["Table1Monthly"].ref)
    assert ws.cell(min_row + 1, min_col + 3).number_format == "0.0%"
    assert ws.cell(min_row + 1, min_col + 14).number_format == "0.0%"
    rep_headers, rep_rows = _table_contents(ws, "Table1Repeated")
    assert rep_headers == HEADERS_REPEATED_BASE + ["2026-01", "2026-02"]
    assert rep_rows == [
        ["LGTM", "praise", 2, 2, 0, 2, 0],
        ["must fix", "blocker", 2, 2, 0, 1, 1],
    ]


def test_sheet1_dashboard_top10_note_when_more_groups(tmp_path):
    bodies = []
    for i in range(11):
        bodies.extend([f"issue {i:02d}", f"issue {i:02d}"])
    jira = {
        "tickets": [{"source": "jira", "key": "J-1", "project": "J", "type": "Story",
                     "title": "T", "status": "Open", "status_category": "open",
                     "created": "2026-01-01T00:00:00Z",
                     "updated": "2026-01-01T00:00:00Z", "closed": None}],
        "ticket_comments": [
            {"source": "jira", "ticket_key": "J-1", "author": "a",
             "created": f"2026-01-02T00:{i:02d}:00Z", "body": body}
            for i, body in enumerate(bodies)
        ],
    }
    rep = _report(tmp_path, months={"2026-01": ["J-1"]}, jira=jira)
    wb = load_workbook(write_excel_report(rep, tmp_path / "reports"))
    ws = wb["1 Tổng quan"]
    rep_headers, rep_rows = _table_contents(ws, "Table1Repeated")
    assert rep_headers == HEADERS_REPEATED_BASE + [
        "2025-08", "2025-09", "2025-10", "2025-11", "2025-12", "2026-01",
    ]
    assert len(rep_rows) == 10
    assert [r[0] for r in rep_rows] == [f"issue {i:02d}" for i in range(10)]
    note = ("Chỉ hiển thị 10 nhóm lặp lại nhiều nhất; tổng số nhóm lặp lại trong "
            "từng tháng xem cột 'Số nhóm lặp lại'.")
    assert note in [c.value for row in ws.iter_rows() for c in row]
    _, rows = _table_contents(ws, "Table1Monthly")
    last = rows[-1]
    assert last[0] == "2026-01" and last[16] == 22 and last[17] == 11


def test_sheet1_dashboard_repeated_body_text_safety(tmp_path):
    long_body = "x" * 40000
    bodies = ["=cmd()", "<script>alert(1)</script>", "bad\x00char", long_body]
    comments = []
    for i, body in enumerate(bodies):
        for j in range(2):
            comments.append({
                "source": "jira", "ticket_key": "J-1", "author": "a",
                "created": f"2026-01-02T0{i}:0{j}:00Z", "body": body,
            })
    jira = {
        "tickets": [{"source": "jira", "key": "J-1", "project": "J", "type": "Story",
                     "title": "T", "status": "Open", "status_category": "open",
                     "created": "2026-01-01T00:00:00Z",
                     "updated": "2026-01-01T00:00:00Z", "closed": None}],
        "ticket_comments": comments,
    }
    rep = _report(tmp_path, months={"2026-01": ["J-1"]}, jira=jira)
    wb = load_workbook(write_excel_report(rep, tmp_path / "reports"))
    ws = wb["1 Tổng quan"]
    _, rows = _table_contents(ws, "Table1Repeated")
    by_val = {r[0]: r for r in rows}
    assert by_val["=cmd()"][1] == "unclassified"
    assert "<script>alert(1)</script>" in by_val
    assert "badchar" in by_val
    assert "x" * 32767 in by_val
    cmd_cells = [c for row in ws.iter_rows() for c in row if c.value == "=cmd()"]
    assert cmd_cells and all(c.data_type == "s" for c in cmd_cells)
    assert all(c.data_type != "f" for s in wb.worksheets for row in s.iter_rows() for c in row)


def test_sheet1_dashboard_has_five_native_charts(tmp_path):
    rep = _dashboard_report(tmp_path)
    path = write_excel_report(rep, tmp_path / "reports")
    wb = load_workbook(path)
    ws = wb["1 Tổng quan"]
    assert len(ws._charts) == 5
    min_col, min_row, max_col, max_row = range_boundaries(ws.tables["Table1Monthly"].ref)
    first, last = min_row + 1, max_row
    with zipfile.ZipFile(path) as z:
        names = sorted(
            n for n in z.namelist()
            if n.startswith("xl/charts/chart") and n.endswith(".xml")
        )
        assert len(names) == 5
        xmls = [z.read(n).decode("utf-8") for n in names]

    def chart_xml(title):
        hits = [x for x in xmls if f"<a:t>{title}</a:t>" in x]
        assert len(hits) == 1, title
        return hits[0]

    sheet = "'1 Tổng quan'"

    def col_range(col):
        return f"{sheet}!${col}${first}:${col}${last}"

    c1 = chart_xml("Ticket theo tháng")
    assert "<barChart" in c1 and "<lineChart" in c1 and c1.count("<valAx") == 2
    assert c1.count("majorGridlines") == 1
    for col in ("A", "B", "C", "D"):
        assert col_range(col) in c1

    c2 = chart_xml("PR theo tháng")
    assert "<barChart" in c2 and "<lineChart" in c2 and c2.count("<valAx") == 2
    assert c2.count("majorGridlines") == 1
    for col in ("A", "F", "G", "I"):
        assert col_range(col) in c2

    c3 = chart_xml("Thời gian xử lý trung vị theo tháng")
    assert "<lineChart" in c3 and "<barChart" not in c3
    assert c3.count("majorGridlines") == 1
    for col in ("A", "K", "L"):
        assert col_range(col) in c3

    c4 = chart_xml("Comment blocker/major theo tháng")
    assert "<barChart" in c4 and "<lineChart" not in c4
    assert 'grouping val="stacked"' in c4
    assert c4.count("majorGridlines") == 1
    for col in ("A", "M", "N"):
        assert col_range(col) in c4

    c5 = chart_xml("Comment lặp lại theo tháng")
    assert "<barChart" in c5 and "<lineChart" in c5
    assert c5.count("<valAx") == 1
    assert c5.count("majorGridlines") == 1
    assert "Số lượng" in c5
    for col in ("A", "Q", "R"):
        assert col_range(col) in c5


def test_empty_report_dashboard_still_has_five_charts(tmp_path):
    rep = _report(tmp_path, months={"2026-01": []})
    path = write_excel_report(rep, tmp_path / "reports")
    wb = load_workbook(path)
    assert len(wb["1 Tổng quan"]._charts) == 5
    with zipfile.ZipFile(path) as z:
        charts = [
            n for n in z.namelist()
            if n.startswith("xl/charts/chart") and n.endswith(".xml")
        ]
    assert len(charts) == 5
