import datetime as dt

from openpyxl import load_workbook

from metrics.excel_report import write_excel_report
from tests.test_report import _report

HEADERS_TICKET = [
    "Key", "Nguồn", "Loại", "Tiêu đề", "Status", "Priority", "Points",
    "Tạo lúc (UTC)", "Cập nhật lúc (UTC)", "Đóng lúc (UTC)", "Lead time (ngày)",
    "Độ khó", "Điểm độ khó", "Số comment", "Comment blocker/major", "Số PR liên kết",
]


def _headers(ws):
    return [c.value for c in ws[1]]


def _rows(ws):
    return [[c.value for c in row] for row in ws.iter_rows(min_row=2)]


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
    assert "1 Ticket" in wb.sheetnames
    ws = wb["1 Ticket"]
    assert _headers(ws) == HEADERS_TICKET
    assert _rows(ws) == [
        ["J-1", "jira", "Story", "Fix login", "Done", "High", 3,
         dt.datetime(2026, 1, 1, 0, 0), dt.datetime(2026, 1, 3, 0, 0),
         dt.datetime(2026, 1, 3, 0, 0), 2.0, "medium", 5.29, 3, 1, 1],
        ["J-2", "jira", "Bug", "Open bug", "Open", "Low", None,
         dt.datetime(2025, 12, 20, 0, 0), dt.datetime(2025, 12, 20, 0, 0),
         None, None, "low", 0.5, 1, 1, 0],
    ]
    assert "Table1Ticket" in ws.tables
    assert ws.tables["Table1Ticket"].ref == "A1:P3"
    assert ws.freeze_panes == "A2"


def test_write_excel_report_path_and_empty_sheet(tmp_path):
    rep = _report(tmp_path, months={"2026-01": []})
    path = write_excel_report(rep, tmp_path / "nested" / "out", filename="custom.xlsx")
    assert path == tmp_path / "nested" / "out" / "custom.xlsx"
    wb = load_workbook(path)
    ws = wb["1 Ticket"]
    assert _headers(ws) == HEADERS_TICKET
    assert ws.max_row == 1
    assert len(ws.tables) == 0
    assert ws.auto_filter.ref == "A1:P1"


def test_sheet1_formula_like_title_is_text(tmp_path):
    rep = _sheet1_report(tmp_path, title="=cmd()")
    wb = load_workbook(write_excel_report(rep, tmp_path / "reports"))
    ws = wb["1 Ticket"]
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
    ws = wb["2 Ticket theo tháng"]
    assert _headers(ws) == HEADERS_ACTIVE
    assert _rows(ws) == [
        ["2025-12", "J-1", "Carry over", "Done", dt.datetime(2026, 1, 3), 1, 0],
        ["2025-12", "J-2", "Dec only", "Done", dt.datetime(2025, 12, 20), 1, 0],
        ["2025-12", "J-4", "Comment active", "Open", None, 0, 0],
        ["2026-01", "J-1", "Carry over", "Done", dt.datetime(2026, 1, 3), 1, 1],
        ["2026-01", "J-3", "Jan new", "Open", None, 1, 0],
        ["2026-01", "J-4", "Comment active", "Open", None, 1, 0],
    ]
    assert ws.tables["Table2TicketByMonth"].ref == "A1:G7"


HEADERS_LOG = ["Ticket key", "Nguồn", "Ngày giờ (UTC)", "Nội dung"]
HEADERS_PR = [
    "Nguồn", "Repo", "Số PR", "Tiêu đề", "Trạng thái", "Tạo lúc (UTC)",
    "Merge lúc (UTC)", "Ticket key", "Ticket tiêu đề", "Ticket status",
]


def test_sheet3_ticket_comment_log_and_sheet4_pr_pairs(tmp_path):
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

    ws3 = wb["3 Nhật ký comment"]
    assert _headers(ws3) == HEADERS_LOG
    assert _rows(ws3) == [
        ["B-1", "backlog", dt.datetime(2026, 1, 3, 1, 0), None],
        ["J-1", "jira", dt.datetime(2025, 12, 28, 0, 0), "調査結果を共有します"],
        ["J-1", "jira", dt.datetime(2026, 1, 2, 0, 0), "実装しました"],
        ["J-2", "jira", dt.datetime(2026, 1, 5, 0, 0), "LGTM"],
    ]
    assert ws3.tables["Table3CommentLog"].ref == "A1:D5"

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
    "1 Ticket": HEADERS_TICKET,
    "2 Ticket theo tháng": HEADERS_ACTIVE,
    "3 Nhật ký comment": HEADERS_LOG,
    "4 PR x Ticket": HEADERS_PR,
    "5 Comment": HEADERS_COMMENT,
    "6 Phân loại comment": HEADERS_CROSSTAB,
}
SHEET_NAMES = list(ALL_HEADERS)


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
    for name in SHEET_NAMES[:5]:
        ws = wb[name]
        assert _headers(ws) == ALL_HEADERS[name]
        assert ws.max_row == 1
        assert len(ws.tables) == 0
    ws6 = wb["6 Phân loại comment"]
    assert _headers(ws6) == HEADERS_CROSSTAB
    assert _rows(ws6) == [[label] + [0] * 8 for label in LABELS] + [["Tổng"] + [0] * 8]
    assert len(ws6.tables) == 0
    for name in SHEET_NAMES:
        for header in ALL_HEADERS[name]:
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

    title_cell = wb["1 Ticket"].cell(row=2, column=4)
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
    assert [r[0] for r in _rows(wb["1 Ticket"])] == ["J-1", "J-2"]
    assert [r[:2] for r in _rows(wb["2 Ticket theo tháng"])] == [
        ["2026-01", "J-1"], ["2026-02", "J-2"],
    ]
    assert [r[0] for r in _rows(wb["3 Nhật ký comment"])] == ["J-1", "J-2"]
    assert [r[7] for r in _rows(wb["4 PR x Ticket"])] == ["J-1", "J-2"]
    assert len(_rows(wb["5 Comment"])) == 4
    assert _rows(wb["6 Phân loại comment"])[-1][-1] == 4
