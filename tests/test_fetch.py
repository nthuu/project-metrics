import fetch


def test_map_github_pr():
    raw = {
        "number": 7, "title": "PROJ-1 fix", "body": "desc",
        "head": {"ref": "proj-1-fix"}, "user": {"login": "alice"},
        "state": "closed", "created_at": "2026-01-02T00:00:00Z",
        "merged_at": "2026-01-03T00:00:00Z", "closed_at": "2026-01-03T00:00:00Z",
        "requested_reviewers": [{"login": "bob"}],
    }
    detail = {"changed_files": 4, "additions": 30, "deletions": 10, "commits": 2}
    out = fetch.map_github_pr(raw, "o/r", detail=detail)
    assert out["number"] == 7 and out["branch"] == "proj-1-fix"
    assert out["reviewers"] == ["bob"]
    assert out["files_changed"] == 4 and out["additions"] == 30
    assert out["deletions"] == 10 and out["commits_count"] == 2


def test_map_azure_pr():
    raw = {
        "pullRequestId": 12, "title": "J-2", "description": "d",
        "sourceRefName": "refs/heads/j-2-work", "createdBy": {"uniqueName": "alice@x"},
        "status": "completed", "creationDate": "2026-01-02T00:00:00Z",
        "closedDate": "2026-01-04T00:00:00Z",
        "reviewers": [{"uniqueName": "bob@x"}],
    }
    out = fetch.map_azure_pr(raw, "repo1")
    assert out["number"] == 12 and out["branch"] == "j-2-work"
    assert out["state"] == "merged" and out["merged_at"] == "2026-01-04T00:00:00Z"
    assert out["reviewers"] == ["bob@x"]


def test_map_jira_issue_and_comment():
    raw = {
        "key": "J-2",
        "fields": {
            "project": {"key": "J"}, "summary": "s",
            "status": {"name": "Done", "statusCategory": {"key": "done"}},
            "issuetype": {"name": "Story"}, "priority": {"name": "High"},
            "customfield_10016": 5,
            "created": "2026-01-01T00:00:00.000+0900",
            "updated": "2026-01-02T00:00:00.000+0900",
            "resolutiondate": "2026-01-02T00:00:00.000+0900",
            "assignee": {"displayName": "Alice"}, "reporter": {"displayName": "Bob"},
            "labels": ["a"],
        },
    }
    out = fetch.map_jira_issue(raw, "customfield_10016")
    assert out["points"] == 5 and out["status_category"] == "done"
    assert out["type"] == "Story" and out["labels"] == ["a"]
    c = fetch.map_jira_comment(
        {"author": {"displayName": "Alice"}, "created": "2026-01-01T00:00:00.000+0900",
         "body": "must fix"}, "J-2",
    )
    assert c["ticket_key"] == "J-2" and c["author"] == "Alice"


def test_map_backlog_issue():
    raw = {
        "issueKey": "EX-3", "summary": "s", "estimatedHours": 4,
        "status": {"id": 4, "name": "Closed"},
        "issueType": {"name": "Bug"}, "priority": {"name": "High"},
        "created": "2026-01-01T00:00:00Z", "updated": "2026-01-02T00:00:00Z",
        "assignee": {"name": "Alice"}, "createdUser": {"name": "Bob"},
        "category": [{"name": "c1"}],
    }
    out = fetch.map_backlog_issue(raw, "EX")
    assert out["key"] == "EX-3" and out["points"] == 4
    assert out["status_category"] == "done" and out["closed"] == "2026-01-02T00:00:00Z"
