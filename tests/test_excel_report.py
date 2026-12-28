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
