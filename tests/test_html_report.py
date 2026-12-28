from metrics.html_report import write_html_report
from tests.test_report import _report


def test_write_html_report_self_contained(tmp_path):
    github = {
        "prs": [{
            "source": "github", "repo": "o/r", "number": 1, "title": "J-1 fix",
            "branch": "j-1", "author": "alice", "state": "closed",
            "created": "2026-01-02T00:00:00Z", "merged_at": "2026-01-02T12:00:00Z",
            "closed_at": "2026-01-02T12:00:00Z", "additions": 10, "deletions": 20,
        }],
        "pr_comments": [{
            "source": "github", "repo": "o/r", "pr_number": 1, "kind": "review_comment",
            "author": "bob", "created": "2026-01-02T02:00:00Z", "body": "must fix",
        }],
    }
    jira = {
        "tickets": [{
            "source": "jira", "key": "J-1", "project": "J", "type": "Story",
            "title": "Fix login", "status": "Done", "status_category": "done",
            "created": "2026-01-01T00:00:00Z", "updated": "2026-01-03T00:00:00Z",
            "closed": "2026-01-03T00:00:00Z",
        }],
        "ticket_comments": [{
            "source": "jira", "ticket_key": "J-1", "author": "a",
            "created": "2026-01-02T00:00:00Z", "body": "バグです",
        }],
    }
    rep = _report(tmp_path, months={"2026-01": ["J-1"]}, github=github, jira=jira)
    path = write_html_report(rep, tmp_path / "reports")
    assert path == tmp_path / "reports" / "t-2026-01.html"
    html = path.read_text(encoding="utf-8")
    assert html.lower().startswith("<!doctype html>")
    assert "t" in html and "2026-01" in html
    assert "must fix" in html and "バグです" in html
    assert "<svg" in html
    assert "http://" not in html and "https://" not in html
    assert "<script src" not in html and "<link" not in html
    assert "parseFloat" not in html
    for anchor in ('id="overview"', 'id="pr"', 'id="comments"', 'id="repeated"',
                   'id="tickets"', 'id="trend"', 'id="retro"', 'id="detail"'):
        assert anchor in html


def test_html_report_escapes_untrusted_text(tmp_path):
    github = {
        "prs": [{
            "source": "github", "repo": "o/r", "number": 1,
            "title": "<img src=x onerror=alert(1)>", "branch": "j-1",
            "author": "alice", "created": "2026-01-02T00:00:00Z", "state": "open",
        }],
        "pr_comments": [{
            "source": "github", "repo": "o/r", "pr_number": 1, "kind": "review_comment",
            "author": "bob", "created": "2026-01-02T02:00:00Z",
            "body": "<script>alert(1)</script> =cmd()\n" + "x" * 5000,
        }],
    }
    rep = _report(tmp_path, months={"2026-01": []}, github=github)
    html = write_html_report(rep, tmp_path / "reports").read_text(encoding="utf-8")
    assert "<script>alert(1)</script>" not in html
    assert "<img src=x" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "&lt;img src=x onerror=alert(1)&gt;" in html
    assert "x" * 100 in html


def test_html_report_handles_missing_values(tmp_path):
    rep = _report(tmp_path, months={"2026-01": ["J-1"]})
    path = write_html_report(rep, tmp_path / "nested" / "out", filename="custom.html")
    assert path == tmp_path / "nested" / "out" / "custom.html"
    html = path.read_text(encoding="utf-8")
    assert "—" in html
    assert ">None<" not in html and ">nan<" not in html
    assert "Chưa có dữ liệu" in html
    assert "Chưa có comment lặp lại" in html


def test_detail_tables_scoped_to_report_month(tmp_path):
    github = {
        "prs": [
            {"source": "github", "repo": "o/r", "number": 1, "title": "JanPR",
             "branch": "j-1", "author": "alice", "state": "closed",
             "created": "2026-01-05T00:00:00Z", "merged_at": "2026-01-06T00:00:00Z"},
            {"source": "github", "repo": "o/r", "number": 2, "title": "FebPR",
             "branch": "j-2", "author": "alice", "state": "closed",
             "created": "2026-02-05T00:00:00Z", "merged_at": "2026-02-06T00:00:00Z"},
        ],
        "pr_comments": [],
    }
    jira = {
        "tickets": [
            {"source": "jira", "key": "J-1", "project": "J", "type": "Story",
             "title": "Jan ticket", "status": "Done", "status_category": "done",
             "created": "2026-01-01T00:00:00Z", "updated": "2026-01-03T00:00:00Z",
             "closed": "2026-01-03T00:00:00Z"},
            {"source": "jira", "key": "J-2", "project": "J", "type": "Story",
             "title": "Feb ticket", "status": "Done", "status_category": "done",
             "created": "2026-02-01T00:00:00Z", "updated": "2026-02-03T00:00:00Z",
             "closed": "2026-02-03T00:00:00Z"},
        ],
        "ticket_comments": [],
    }
    rep = _report(
        tmp_path, month="2026-02",
        months={"2026-01": ["J-1"], "2026-02": ["J-2"]},
        github=github, jira=jira,
    )
    html = write_html_report(rep, tmp_path / "reports").read_text(encoding="utf-8")
    assert "J-2" in html and "FebPR" in html
    assert "J-1" not in html and "JanPR" not in html


def test_language_switch_defaults_to_vietnamese(tmp_path):
    rep = _report(tmp_path, months={"2026-01": ["J-1"]})
    html = write_html_report(rep, tmp_path / "reports").read_text(encoding="utf-8")
    assert '<html lang="vi"' in html
    assert 'class="lang-btn" data-lang="vi" aria-pressed="true"' in html
    assert 'class="lang-btn" data-lang="en" aria-pressed="false"' in html
    assert 'data-i18n="sec.overview"' in html
    assert "Tổng quan" in html
    assert "No data yet" in html  # EN dictionary embedded, VI remains default markup
    assert "report-lang" in html


def test_html_report_accessible_controls_and_percentages(tmp_path):
    github = {
        "prs": [{
            "source": "github", "repo": "o/r", "number": 1, "title": "J-1",
            "branch": "j-1", "author": "alice", "state": "closed",
            "created": "2026-01-02T00:00:00Z", "merged_at": "2026-01-02T12:00:00Z",
        }],
        "pr_comments": [{
            "source": "github", "repo": "o/r", "pr_number": 1, "kind": "review_comment",
            "author": "bob", "created": "2026-01-02T02:00:00Z", "body": "must fix",
        }],
    }
    jira = {
        "tickets": [{
            "source": "jira", "key": "J-1", "project": "J", "type": "Story",
            "title": "Fix login", "status": "Done", "status_category": "done",
            "created": "2026-01-01T00:00:00Z", "updated": "2026-01-03T00:00:00Z",
            "closed": "2026-01-03T00:00:00Z",
        }],
        "ticket_comments": [],
    }
    rep = _report(tmp_path, months={"2026-01": ["J-1"]}, github=github, jira=jira)
    html = write_html_report(rep, tmp_path / "reports").read_text(encoding="utf-8")
    assert "100%" in html
    assert '<th scope="col">' in html
    assert 'class="table-scroll"' in html
    assert 'class="filter-clear"' in html
    assert 'class="filter-empty" hidden' in html
    assert 'class="sr-only"' in html
    assert 'data-i18n-aria="chart.comments.aria"' in html
    assert 'aria-label="Phân bố nhãn comment: ' in html
    assert "overflow-x: clip" in html
    assert "No matching rows" in html


def test_html_report_theme_toggle(tmp_path):
    rep = _report(tmp_path, months={"2026-01": ["J-1"]})
    html = write_html_report(rep, tmp_path / "reports").read_text(encoding="utf-8")
    assert 'data-theme-choice="light"' in html
    assert 'data-theme-choice="dark"' in html
    assert 'data-i18n="theme.dark"' in html and "theme.dark" in html
    assert 'data-i18n-aria="theme.group"' in html
    assert "report-theme" in html
    assert ':root[data-theme="dark"]' in html
    assert ':root:not([data-theme="light"])' in html
    assert '<meta name="color-scheme" content="light dark">' in html


def test_trend_chart_axis_label_not_clipped():
    import re

    from metrics.html_report import _svg_line

    svg = _svg_line(["2026-11", "2026-12"], [0.1, 0.2])
    tick = re.findall(
        r'<text x="([^"]+)" y="[^"]+" text-anchor="([^"]+)" class="svg-label">2026-12</text>',
        svg,
    )
    assert tick == [("702.0", "end")]
    single = _svg_line(["2026-12"], [0.1])
    assert 'text-anchor="middle" class="svg-label">2026-12<' in single


def test_html_report_shows_repeated_comments(tmp_path):
    github = {
        "prs": [
            {"source": "github", "repo": "o/r", "number": 1, "title": "a",
             "branch": "a", "author": "alice", "created": "2026-01-02T00:00:00Z",
             "state": "open"},
            {"source": "github", "repo": "o/r", "number": 2, "title": "b",
             "branch": "b", "author": "alice", "created": "2026-01-03T00:00:00Z",
             "state": "open"},
        ],
        "pr_comments": [
            {"source": "github", "repo": "o/r", "pr_number": 1, "kind": "review_comment",
             "author": "bob", "created": "2026-01-02T01:00:00Z", "body": "must fix"},
            {"source": "github", "repo": "o/r", "pr_number": 2, "kind": "review_comment",
             "author": "bob", "created": "2026-01-03T01:00:00Z", "body": "must fix"},
        ],
    }
    rep = _report(tmp_path, months={"2026-01": []}, github=github)
    html = write_html_report(rep, tmp_path / "reports").read_text(encoding="utf-8")
    assert 'id="repeated"' in html
    assert "×2" in html
    assert "must fix" in html
    assert "nhóm lặp lại" in html


def test_html_range_report_shows_period_and_scope(tmp_path):
    github = {
        "prs": [
            {"source": "github", "repo": "o/r", "number": 1, "title": "J-1 JanPR",
             "branch": "j-1", "author": "alice", "state": "closed",
             "created": "2026-01-05T00:00:00Z", "merged_at": "2026-01-06T00:00:00Z"},
            {"source": "github", "repo": "o/r", "number": 2, "title": "J-2 FebPR",
             "branch": "j-2", "author": "alice", "state": "closed",
             "created": "2026-02-05T00:00:00Z", "merged_at": "2026-02-06T00:00:00Z"},
            {"source": "github", "repo": "o/r", "number": 3, "title": "J-3 MarPR",
             "branch": "j-3", "author": "alice", "state": "closed",
             "created": "2026-03-05T00:00:00Z", "merged_at": "2026-03-06T00:00:00Z"},
        ],
        "pr_comments": [],
    }
    jira = {"tickets": [
        {"source": "jira", "key": "J-1", "project": "J", "title": "T1",
         "status": "Done", "status_category": "done", "type": "Story",
         "created": "2026-01-01T00:00:00Z", "updated": "2026-01-02T00:00:00Z",
         "closed": "2026-01-02T00:00:00Z"},
        {"source": "jira", "key": "J-2", "project": "J", "title": "T2",
         "status": "Done", "status_category": "done", "type": "Story",
         "created": "2026-02-01T00:00:00Z", "updated": "2026-02-02T00:00:00Z",
         "closed": "2026-02-02T00:00:00Z"},
        {"source": "jira", "key": "J-3", "project": "J", "title": "T3",
         "status": "Done", "status_category": "done", "type": "Story",
         "created": "2026-03-01T00:00:00Z", "updated": "2026-03-02T00:00:00Z",
         "closed": "2026-03-02T00:00:00Z"},
    ], "ticket_comments": []}
    rep = _report(
        tmp_path, month="2026-01", to_month="2026-02",
        months={"2026-01": ["J-1"], "2026-02": ["J-2"], "2026-03": ["J-3"]},
        github=github, jira=jira,
    )
    path = write_html_report(rep, tmp_path / "reports")
    assert path == tmp_path / "reports" / "t-2026-01_2026-02.html"
    html = path.read_text(encoding="utf-8")
    assert "Kỳ 2026-01 – 2026-02" in html
    assert 'data-from-month="2026-01"' in html
    assert 'data-to-month="2026-02"' in html
    assert 'data-period-en="Period 2026-01 – 2026-02"' in html
    assert "data-month=" not in html
    assert "JanPR" in html and "FebPR" in html and "MarPR" not in html
    assert "<td>J-1</td>" in html and "<td>J-2</td>" in html
    assert "<td>J-3</td>" not in html
    assert "Tỷ lệ hoàn thành ticket trong kỳ" in html


def test_html_single_month_keeps_month_period_label(tmp_path):
    rep = _report(tmp_path, months={"2026-01": ["J-1"]})
    path = write_html_report(rep, tmp_path / "reports")
    assert path == tmp_path / "reports" / "t-2026-01.html"
    html = path.read_text(encoding="utf-8")
    assert "Tháng 2026-01" in html
    assert 'data-period-en="Month 2026-01"' in html
    assert "Tỷ lệ hoàn thành ticket trong kỳ" in html
