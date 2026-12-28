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


def test_map_github_review_submitted_at():
    out = fetch.map_github_comment(
        {"user": {"login": "bob"}, "submitted_at": "2026-01-02T00:30:00Z", "body": ""},
        "o/r", 1, "review_summary",
    )
    assert out["created"] == "2026-01-02T00:30:00Z"


def test_map_backlog_resolved_is_done():
    out = fetch.map_backlog_issue(
        {"issueKey": "EX-1", "status": {"id": 3, "name": "Resolved"},
         "updated": "2026-01-02T00:00:00Z"},
        "EX",
    )
    assert out["status_category"] == "done"


class _FakeResp:
    def __init__(self, data):
        self._data = data
        self.status_code = 200

    def json(self):
        return self._data


class _FakeSession:
    def __init__(self, by_page):
        self.by_page = by_page
        self.calls = 0

    def get(self, url, headers=None, params=None, timeout=None):
        self.calls += 1
        return _FakeResp(self.by_page[(params or {}).get("page", 1)])


def test_github_list_paginates():
    pages = {1: [{"id": i} for i in range(100)], 2: [{"id": 100}]}
    sess = _FakeSession(pages)
    items = fetch.github_list(sess, "https://api.github.com/x", {}, {})
    assert len(items) == 101 and sess.calls == 2


class _JiraFakeSession:
    def __init__(self):
        self.calls = []

    def get(self, url, headers=None, params=None, timeout=None):
        self.calls.append(params["startAt"])
        if params["startAt"] == 0:
            return _FakeResp({"comments": [{"id": 1}], "total": 2, "startAt": 0})
        return _FakeResp({"comments": [{"id": 2}], "total": 2, "startAt": 1})


def test_jira_comments_paginate():
    sess = _JiraFakeSession()
    comments = fetch.jira_comments(sess, "https://jira/rest/api/3/issue/J-1/comment")
    assert [c["id"] for c in comments] == [1, 2] and sess.calls == [0, 1]


def test_before_end():
    import datetime as dt

    end = dt.datetime(2026, 2, 1, tzinfo=dt.timezone.utc)
    assert fetch.before_end("2026-01-31T23:59:59Z", end)
    assert not fetch.before_end("2026-02-01T00:00:00Z", end)
    assert fetch.before_end(None, end)


class _HttpResp:
    def __init__(self, status=200, data=None):
        self.status_code = status
        self._data = data

    def json(self):
        return self._data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


class _Http:
    def __init__(self, handler):
        self.handler = handler
        self.calls = []

    def get(self, url, headers=None, params=None, timeout=None):
        self.calls.append((url, headers or {}, params or {}))
        return self.handler(url, headers or {}, params or {})


def test_request_json_retries_on_5xx_then_succeeds():
    responses = [_HttpResp(500), _HttpResp(200, {"ok": 1})]
    sleeps = []
    http = _Http(lambda url, headers, params: responses.pop(0))
    out = fetch.request_json(http, "https://x", retries=2, backoff=1.0, sleep=sleeps.append)
    assert out == {"ok": 1} and sleeps == [1.0]


def test_request_json_raises_on_4xx_without_retry():
    import pytest

    calls = []

    def handler(url, headers, params):
        calls.append(1)
        return _HttpResp(404)

    http = _Http(handler)
    with pytest.raises(RuntimeError, match="404"):
        fetch.request_json(http, "https://x", retries=3, backoff=0, sleep=lambda s: None)
    assert len(calls) == 1


def test_fetch_github_connector_end_to_end():
    import datetime as dt

    pr1 = {
        "number": 1, "title": "J-1 fix", "body": "d", "head": {"ref": "j-1"},
        "user": {"login": "alice"}, "state": "closed",
        "created_at": "2026-01-02T00:00:00Z", "updated_at": "2026-01-10T00:00:00Z",
        "merged_at": "2026-01-03T00:00:00Z", "closed_at": "2026-01-03T00:00:00Z",
        "requested_reviewers": [],
    }
    pr_old = {
        **pr1, "number": 2, "created_at": "2025-11-01T00:00:00Z",
        "updated_at": "2025-11-02T00:00:00Z", "merged_at": "2025-11-03T00:00:00Z",
        "closed_at": "2025-11-03T00:00:00Z",
    }
    pr_open = {
        **pr1, "number": 3, "state": "open", "created_at": "2025-10-01T00:00:00Z",
        "updated_at": "2025-10-02T00:00:00Z", "merged_at": None, "closed_at": None,
    }

    def handler(url, headers, params):
        if url.endswith("/pulls") and params.get("state") == "all":
            return _HttpResp(200, [pr1, pr_old] if params["page"] == 1 else [])
        if url.endswith("/pulls") and params.get("state") == "open":
            return _HttpResp(200, [pr_open])
        if url.endswith("/pulls/1"):
            return _HttpResp(200, {"changed_files": 2, "additions": 3, "deletions": 4, "commits": 1})
        if url.endswith("/pulls/3"):
            return _HttpResp(200, {"changed_files": 0, "additions": 0, "deletions": 0, "commits": 0})
        if url.endswith("/pulls/1/comments"):
            return _HttpResp(200, [{
                "user": {"login": "bob"}, "created_at": "2026-01-02T01:00:00Z",
                "body": "must fix", "path": "a.py",
            }])
        if url.endswith("/pulls/1/reviews"):
            return _HttpResp(200, [{
                "user": {"login": "bob"}, "submitted_at": "2026-01-02T00:30:00Z", "body": "",
            }])
        return _HttpResp(200, [])

    http = _Http(handler)
    out = fetch.fetch_github(["o/r"], dt.date(2026, 1, 1), dt.date(2026, 1, 31), "tok", http=http)
    assert sorted(p["number"] for p in out["prs"]) == [1, 3]
    assert sorted(c["kind"] for c in out["pr_comments"]) == ["review_comment", "review_summary"]
    review = [c for c in out["pr_comments"] if c["kind"] == "review_summary"][0]
    assert review["created"] == "2026-01-02T00:30:00Z"
    assert http.calls[0][1]["Authorization"] == "Bearer tok"


def test_fetch_azure_connector_end_to_end():
    import datetime as dt

    pr = {
        "pullRequestId": 12, "title": "J-2", "description": "d",
        "sourceRefName": "refs/heads/j-2", "createdBy": {"uniqueName": "alice@x"},
        "status": "completed", "creationDate": "2026-01-02T00:00:00Z",
        "closedDate": "2026-01-03T00:00:00Z", "reviewers": [],
    }
    threads = {"value": [{
        "threadContext": {"filePath": "a.py"},
        "comments": [{"author": {"uniqueName": "bob@x"}, "content": "must fix",
                      "publishedDate": "2026-01-02T01:00:00Z"}],
    }]}

    def handler(url, headers, params):
        if url.endswith("/pullrequests"):
            return _HttpResp(200, {"value": [pr]})
        if url.endswith("/threads"):
            return _HttpResp(200, threads)
        return _HttpResp(200, {})

    out = fetch.fetch_azure(["r1"], dt.date(2026, 1, 1), dt.date(2026, 1, 31),
                            "org", "proj", "pat", http=_Http(handler))
    prs, comments = out["prs"], out["pr_comments"]
    assert len(prs) == 1 and prs[0]["number"] == 12 and prs[0]["state"] == "merged"
    assert len(comments) == 1 and comments[0]["body"] == "must fix"
    assert comments[0]["file_path"] == "a.py"


def test_fetch_azure_connector_sends_basic_auth():
    import datetime as dt

    captured = {}

    def handler(url, headers, params):
        captured.update(headers)
        return _HttpResp(200, {"value": []})

    fetch.fetch_azure(["r1"], dt.date(2026, 1, 1), dt.date(2026, 1, 31),
                      "org", "proj", "pat", http=_Http(handler))
    assert captured["Authorization"].startswith("Basic ")


def test_fetch_backlog_connector_end_to_end():
    import datetime as dt

    issue = {
        "issueKey": "EX-1", "projectId": 1, "summary": "s", "estimatedHours": 4,
        "status": {"id": 2, "name": "In Progress"}, "issueType": {"name": "Bug"},
        "priority": {"name": "High"}, "created": "2026-01-02T00:00:00Z",
        "updated": "2026-01-02T00:00:00Z", "category": [],
    }
    seen_urls = []

    def handler(url, headers, params):
        seen_urls.append(url)
        if url.endswith("/issues/EX-1"):
            return _HttpResp(200, issue)
        if url.endswith("/comments"):
            return _HttpResp(200, [{
                "createdUser": {"name": "bob"}, "created": "2026-01-02T01:00:00Z",
                "content": "バグ",
            }])
        return _HttpResp(200, [])

    out = fetch.fetch_backlog({"EX-1"}, dt.date(2026, 1, 1), dt.date(2026, 1, 31),
                              "space", "secret", http=_Http(handler))
    assert len(out["tickets"]) == 1 and out["tickets"][0]["project"] == "EX"
    assert out["ticket_comments"][0]["body"] == "バグ"
    assert not any("/projects/" in url or url.endswith("/issues") for url in seen_urls)


def test_fetch_backlog_comments_paginate_with_min_id():
    import datetime as dt

    issue = {
        "issueKey": "EX-1", "summary": "s",
        "status": {"id": 2, "name": "In Progress"}, "issueType": {"name": "Bug"},
        "created": "2026-01-02T00:00:00Z", "updated": "2026-01-02T00:00:00Z",
    }
    first_page = [
        {"id": i, "createdUser": {"name": "bob"},
         "created": "2026-01-02T01:00:00Z", "content": f"c{i}"}
        for i in range(1, 101)
    ]
    second_page = [
        {"id": 101, "createdUser": {"name": "bob"},
         "created": "2026-01-03T01:00:00Z", "content": "c101"},
    ]
    comment_params = []

    def handler(url, headers, params):
        if url.endswith("/issues/EX-1"):
            return _HttpResp(200, issue)
        if url.endswith("/comments"):
            comment_params.append(params)
            # Backlog's comment endpoint rejects unknown params such as offset.
            if "offset" in params:
                return _HttpResp(400, {"errors": [{"message": "Invalid parameter."}]})
            if params.get("minId") is None:
                return _HttpResp(200, first_page)
            return _HttpResp(200, second_page if params["minId"] <= 101 else [])
        return _HttpResp(200, [])

    out = fetch.fetch_backlog({"EX-1"}, dt.date(2026, 1, 1), dt.date(2026, 1, 31),
                              "space", "secret", http=_Http(handler))
    assert len(out["ticket_comments"]) == 101
    assert out["ticket_comments"][-1]["body"] == "c101"
    assert all("offset" not in p and p.get("order") == "asc" and p["count"] == 100
               for p in comment_params)
    assert "minId" not in comment_params[0]
    assert comment_params[1]["minId"] == 101


def test_fetch_jira_connector_end_to_end():
    import datetime as dt

    raw = {
        "key": "J-1",
        "fields": {
            "project": {"key": "J"}, "summary": "s",
            "status": {"name": "In Progress", "statusCategory": {"key": "indeterminate"}},
            "issuetype": {"name": "Story"}, "priority": {"name": "High"},
            "customfield_1": 5, "created": "2026-01-02T00:00:00Z",
            "updated": "2026-01-02T00:00:00Z", "labels": [],
        },
    }
    captured = {}

    def handler(url, headers, params):
        captured["headers"] = headers
        if url.endswith("/rest/api/3/search"):
            return _HttpResp(200, {"issues": [raw], "total": 1})
        if url.endswith("/comment"):
            return _HttpResp(200, {"comments": [{
                "author": {"displayName": "bob"}, "created": "2026-01-02T01:00:00Z",
                "body": "must fix",
            }], "total": 1})
        return _HttpResp(200, {})

    out = fetch.fetch_jira(["J"], set(), dt.date(2026, 1, 1), dt.date(2026, 1, 31),
                           "https://jira.example/", "me@x", "tok", "customfield_1",
                           http=_Http(handler))
    assert out["tickets"][0]["key"] == "J-1" and out["tickets"][0]["points"] == 5
    assert out["ticket_comments"][0]["body"] == "must fix"
    assert captured["headers"]["Authorization"].startswith("Basic ")


class _FailResp(_HttpResp):
    def raise_for_status(self):
        if self.status_code >= 400:
            obj = type("FakeResponseObj", (), {"status_code": self.status_code})()
            raise fetch.requests.HTTPError(f"HTTP {self.status_code}", response=obj)


def test_fetch_azure_multiple_projects_skips_missing_repo():
    import datetime as dt

    pr = {
        "pullRequestId": 12, "title": "J-2", "description": "d",
        "sourceRefName": "refs/heads/j-2", "createdBy": {"uniqueName": "alice@x"},
        "status": "completed", "creationDate": "2026-01-02T00:00:00Z",
        "closedDate": "2026-01-03T00:00:00Z", "reviewers": [],
    }
    seen_urls = []

    def handler(url, headers, params):
        seen_urls.append(url)
        if "/projA/" in url and url.endswith("/pullrequests"):
            return _HttpResp(200, {"value": [pr]})
        if "/projA/" in url and url.endswith("/threads"):
            return _HttpResp(200, {"value": []})
        if "/projB/" in url:
            return _FailResp(404)
        return _HttpResp(200, {})

    out = fetch.fetch_azure(
        ["r1"], dt.date(2026, 1, 1), dt.date(2026, 1, 31),
        "org", ["projA", "projB"], "pat", http=_Http(handler),
    )
    assert [p["number"] for p in out["prs"]] == [12]
    assert any("/projA/" in u for u in seen_urls)
    assert any("/projB/" in u for u in seen_urls)


def test_fetch_azure_default_fetches_all_repos_in_each_project():
    import datetime as dt

    def handler(url, headers, params):
        if url.endswith("/_apis/git/repositories"):
            if "/projA/" in url:
                return _HttpResp(200, {"value": [
                    {"name": "r1"}, {"name": "r2"}, {"name": "off", "isDisabled": True},
                ]})
            return _HttpResp(200, {"value": [{"name": "r2"}]})
        if url.endswith("/pullrequests"):
            return _HttpResp(200, {"value": [_azure_pr_raw(1, "t")]})
        if url.endswith("/threads"):
            return _HttpResp(200, {"value": []})
        return _HttpResp(200, {})

    out = fetch.fetch_azure(
        ["*"], dt.date(2026, 1, 1), dt.date(2026, 1, 31),
        "org", ["projA", "projB"], "pat", http=_Http(handler),
    )
    assert sorted(p["repo"] for p in out["prs"]) == [
        "projA/r1", "projA/r2", "projB/r2",
    ]
    empty = fetch.fetch_azure(
        [], dt.date(2026, 1, 1), dt.date(2026, 1, 31),
        "org", ["projA", "projB"], "pat", http=_Http(handler),
    )
    assert empty == {"prs": [], "pr_comments": []}


def test_fetch_github_default_all_org_repos():
    import datetime as dt

    seen = []
    pr = {
        "number": 3, "title": "hello", "body": "d",
        "head": {"ref": "b"}, "user": {"login": "alice"},
        "state": "open", "created_at": "2026-01-02T00:00:00Z",
        "updated_at": "2026-01-02T00:00:00Z",
    }

    def handler(url, headers, params):
        seen.append(url)
        if url.endswith("/orgs/acme/repos"):
            return _HttpResp(200, [
                {"full_name": "acme/a"}, {"full_name": "acme/b"},
            ])
        if url.endswith("/repos/acme/b/pulls"):
            return _HttpResp(200, [pr] if params.get("state") == "all" else [])
        if url.endswith("/repos/acme/b/pulls/3"):
            return _HttpResp(200, {"changed_files": 1, "additions": 1,
                                   "deletions": 0, "commits": 1})
        return _HttpResp(200, [])

    out = fetch.fetch_github(
        ["*"], dt.date(2026, 1, 1), dt.date(2026, 1, 31), "tok",
        orgs=["acme"], http=_Http(handler),
    )
    assert [p["repo"] for p in out["prs"]] == ["acme/b"]
    assert any("/orgs/acme/repos" in u for u in seen)
    assert any("/repos/acme/a/pulls" in u for u in seen)
    assert any("/repos/acme/b/pulls" in u for u in seen)

    import pytest
    with pytest.raises(ValueError):
        fetch.fetch_github(
            ["*"], dt.date(2026, 1, 1), dt.date(2026, 1, 31), "tok",
            orgs=[], http=_Http(handler),
        )
    assert fetch.fetch_github(
        [], dt.date(2026, 1, 1), dt.date(2026, 1, 31), "tok",
        orgs=["acme"], http=_Http(handler),
    ) == {"prs": [], "pr_comments": []}


def test_main_filters_to_selected_team(tmp_path, monkeypatch):
    import json

    teams = tmp_path / "teams.yml"
    teams.write_text(
        "teams:\n"
        "  a:\n"
        "    members: [{name: x, github: gx, azure: ax@x}]\n"
        "    github: {repos: [o/a]}\n"
        "    jira: {projects: []}\n"
        "  b:\n"
        "    members: [{name: y, github: Gy, azure: ay@y}]\n"
        "    github: {repos: [o/b]}\n"
        "    jira: {projects: []}\n",
        encoding="utf-8",
    )
    seen = {}

    def fake_github(repos, since, until, token, *, orgs=(), authors=None):
        seen["github"] = list(repos)
        seen["authors"] = authors
        return {"prs": [], "pr_comments": []}

    monkeypatch.setattr(fetch, "fetch_github", fake_github)
    monkeypatch.setenv("GITHUB_TOKEN", "tok")
    fetch.main([
        "--team", "b", "--sources", "github", "--teams", str(teams),
        "--teams-dir", str(tmp_path / "teams"), "--out", str(tmp_path / "raw"),
    ])
    assert seen["github"] == ["o/b"]
    assert seen["authors"] == {"gy"}
    data = json.loads((tmp_path / "raw" / "b" / "github.json").read_text(encoding="utf-8"))
    assert data == {"prs": [], "pr_comments": []}
    assert not (tmp_path / "raw" / "a").exists()
    assert not (tmp_path / "raw" / "github.json").exists()


def test_main_fetches_each_team_into_own_dir(tmp_path, monkeypatch):
    import json

    teams = tmp_path / "teams.yml"
    teams.write_text(
        "teams:\n"
        "  a:\n"
        "    members: [{name: x, github: gx}]\n"
        "    github: {repos: [o/a]}\n"
        "  b:\n"
        "    members: [{name: y, github: gy}]\n"
        "    github: {repos: [o/b]}\n",
        encoding="utf-8",
    )

    def fake_github(repos, since, until, token, *, orgs=(), authors=None):
        return {"prs": [{"repo": r} for r in repos], "pr_comments": []}

    monkeypatch.setattr(fetch, "fetch_github", fake_github)
    monkeypatch.setenv("GITHUB_TOKEN", "tok")
    fetch.main([
        "--sources", "github", "--teams", str(teams),
        "--teams-dir", str(tmp_path / "teams"), "--out", str(tmp_path / "raw"),
    ])
    a = json.loads((tmp_path / "raw" / "a" / "github.json").read_text(encoding="utf-8"))
    b = json.loads((tmp_path / "raw" / "b" / "github.json").read_text(encoding="utf-8"))
    assert [p["repo"] for p in a["prs"]] == ["o/a"]
    assert [p["repo"] for p in b["prs"]] == ["o/b"]


def test_main_unknown_team_exits(tmp_path):
    import pytest

    teams = tmp_path / "teams.yml"
    teams.write_text(
        "teams:\n  a:\n    members: [{name: x}]\n",
        encoding="utf-8",
    )
    with pytest.raises(SystemExit):
        fetch.main(["--team", "nope", "--teams", str(teams), "--sources", "github",
                    "--out", str(tmp_path / "raw")])


def test_pr_ticket_keys_extracts_active_pr_keys():
    import datetime as dt

    cutoff = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
    end = dt.datetime(2026, 2, 1, tzinfo=dt.timezone.utc)
    prs = [
        {"title": "J-9 fix", "description": "see B-2", "branch": "feature/J-3",
         "created": "2026-01-05T00:00:00Z", "merged_at": None},
        {"title": "J-8", "description": "", "branch": "b",
         "created": "2025-12-20T00:00:00Z", "merged_at": "2026-01-02T00:00:00Z"},
        {"title": "J-7", "description": "", "branch": "b",
         "created": "2025-12-20T00:00:00Z", "merged_at": None},
        {"title": "J-6 boundary", "description": "", "branch": "b",
         "created": "2026-02-01T00:00:00Z", "merged_at": None},
        {"title": "J-5 boundary", "description": "", "branch": "b",
         "created": "2026-01-01T00:00:00Z", "merged_at": None},
        {"title": "X-1 unknown prefix", "description": "", "branch": "b",
         "created": "2026-01-10T00:00:00Z", "merged_at": None},
    ]
    assert fetch._pr_ticket_keys(prs, ["J", "B"], cutoff, end) == {
        "J-9", "B-2", "J-3", "J-8", "J-5",
    }


def test_main_supplements_ticket_keys_from_prs(tmp_path, monkeypatch):
    teams = tmp_path / "teams.yml"
    teams.write_text(
        "teams:\n"
        "  a:\n"
        "    members: [{name: x, github: alice}]\n"
        "    github: {repos: [o/r]}\n"
        "    jira: {projects: [J]}\n",
        encoding="utf-8",
    )
    tdir = tmp_path / "teams" / "a"
    tdir.mkdir(parents=True)
    (tdir / "tickets-2026-01.csv").write_text("key\nJ-1\nB-1\n", encoding="utf-8")
    pr = {"number": 1, "title": "Fix J-9 B-5", "description": "", "branch": "b",
          "created": "2026-01-05T00:00:00Z", "merged_at": None, "state": "open"}
    seen = {}

    def fake_github(repos, since, until, token, *, orgs=(), authors=None):
        return {"prs": [pr], "pr_comments": []}

    def fake_jira(projects, keys, since, until, base_url, email, token,
                  story_points_field=None):
        seen["jira"] = set(keys)
        return {"tickets": [], "ticket_comments": []}

    def fake_backlog(keys, since, until, space, api_key):
        seen["backlog"] = set(keys)
        return {"tickets": [], "ticket_comments": []}

    monkeypatch.setattr(fetch, "fetch_github", fake_github)
    monkeypatch.setattr(fetch, "fetch_jira", fake_jira)
    monkeypatch.setattr(fetch, "fetch_backlog", fake_backlog)
    monkeypatch.setenv("GITHUB_TOKEN", "tok")
    monkeypatch.setenv("JIRA_BASE_URL", "https://jira.example")
    monkeypatch.setenv("JIRA_EMAIL", "e@x")
    monkeypatch.setenv("JIRA_API_TOKEN", "tok")
    monkeypatch.setenv("BACKLOG_SPACE", "space")
    monkeypatch.setenv("BACKLOG_API_KEY", "key")
    fetch.main([
        "--sources", "jira,backlog,github", "--team", "a",
        "--from", "2026-01-01", "--to", "2026-01-31",
        "--teams", str(teams), "--teams-dir", str(tmp_path / "teams"),
        "--out", str(tmp_path / "raw"),
    ])
    assert seen["jira"] == {"J-1", "B-1", "J-9", "B-5"}
    assert seen["backlog"] == {"J-1", "B-1", "J-9", "B-5"}
    assert (tmp_path / "raw" / "a" / "github.json").exists()
    assert (tmp_path / "raw" / "a" / "jira.json").exists()
    assert (tmp_path / "raw" / "a" / "backlog.json").exists()


def _azure_pr_raw(number, title):
    return {
        "pullRequestId": number, "title": title, "description": "d",
        "sourceRefName": "refs/heads/b", "createdBy": {"uniqueName": "alice@x"},
        "status": "completed", "creationDate": "2026-01-02T00:00:00Z",
        "closedDate": "2026-01-03T00:00:00Z", "reviewers": [],
    }


def test_fetch_azure_scopes_identity_by_project():
    import datetime as dt

    def handler(url, headers, params):
        if "/projA/" in url and url.endswith("/pullrequests"):
            return _HttpResp(200, {"value": [_azure_pr_raw(12, "from-A")]})
        if "/projB/" in url and url.endswith("/pullrequests"):
            return _HttpResp(200, {"value": [_azure_pr_raw(12, "from-B")]})
        if url.endswith("/threads"):
            proj = "projA" if "/projA/" in url else "projB"
            return _HttpResp(200, {"value": [{"comments": [{
                "author": {"uniqueName": "bob@x"}, "content": f"note-{proj}",
                "publishedDate": "2026-01-02T01:00:00Z",
            }]}]})
        return _HttpResp(200, {})

    out = fetch.fetch_azure(
        ["r1"], dt.date(2026, 1, 1), dt.date(2026, 1, 31),
        "org", ["projA", "projB"], "pat", http=_Http(handler),
    )
    assert sorted((p["repo"], p["title"]) for p in out["prs"]) == [
        ("projA/r1", "from-A"), ("projB/r1", "from-B"),
    ]
    assert sorted((c["repo"], c["body"]) for c in out["pr_comments"]) == [
        ("projA/r1", "note-projA"), ("projB/r1", "note-projB"),
    ]


def test_fetch_azure_pinned_project_repo_queries_only_that_project():
    import datetime as dt

    seen_urls = []

    def handler(url, headers, params):
        seen_urls.append(url)
        if url.endswith("/pullrequests"):
            return _HttpResp(200, {"value": [_azure_pr_raw(1, "t")]})
        return _HttpResp(200, {"value": []})

    out = fetch.fetch_azure(
        ["projB/r1"], dt.date(2026, 1, 1), dt.date(2026, 1, 31),
        "org", ["projA", "projB"], "pat", http=_Http(handler),
    )
    assert [p["repo"] for p in out["prs"]] == ["projB/r1"]
    assert all("/projB/" in u for u in seen_urls)


def test_fetch_github_filters_prs_by_member_authors():
    import datetime as dt

    prs = [
        {"number": 1, "title": "a", "body": "", "head": {"ref": "b"},
         "user": {"login": "Alice"}, "state": "open",
         "created_at": "2026-01-02T00:00:00Z", "updated_at": "2026-01-02T00:00:00Z"},
        {"number": 2, "title": "b", "body": "", "head": {"ref": "b"},
         "user": {"login": "bob"}, "state": "open",
         "created_at": "2026-01-02T00:00:00Z", "updated_at": "2026-01-02T00:00:00Z"},
    ]
    seen_urls = []

    def handler(url, headers, params):
        seen_urls.append(url)
        if url.endswith("/pulls") and params.get("state") == "all":
            return _HttpResp(200, prs)
        if url.endswith("/pulls/1"):
            return _HttpResp(200, {"changed_files": 1, "additions": 1,
                                   "deletions": 0, "commits": 1})
        return _HttpResp(200, [])

    out = fetch.fetch_github(
        ["o/r"], dt.date(2026, 1, 1), dt.date(2026, 1, 31), "tok",
        authors={"alice"}, http=_Http(handler),
    )
    assert [p["number"] for p in out["prs"]] == [1]
    assert not any(u.endswith("/pulls/2") for u in seen_urls)


def test_fetch_azure_filters_prs_by_member_authors():
    import datetime as dt

    alice = _azure_pr_raw(12, "a")
    bob = _azure_pr_raw(13, "b")
    bob["createdBy"] = {"uniqueName": "bob@x"}
    seen_urls = []

    def handler(url, headers, params):
        seen_urls.append(url)
        if url.endswith("/pullrequests"):
            return _HttpResp(200, {"value": [alice, bob]})
        return _HttpResp(200, {"value": []})

    out = fetch.fetch_azure(
        ["r1"], dt.date(2026, 1, 1), dt.date(2026, 1, 31),
        "org", "proj", "pat", authors={"ALICE@X"}, http=_Http(handler),
    )
    assert [p["number"] for p in out["prs"]] == [12]
    assert not any(u.endswith("/pullrequests/13/threads") for u in seen_urls)
