import argparse
import base64
import datetime as dt
import json
import logging
import time
from pathlib import Path

import requests

from metrics.config import (
    load_teams, months_between, resolve_env, team_sources, ticket_keys_by_month,
)
from metrics.join import extract_ticket_keys

# ponytail: REST direct, no SDKs; pagination loops are sequential (fine for a 1-year report)

log = logging.getLogger("fetch")


def request_json(http, url, *, headers=None, params=None, retries=3, backoff=2.0, sleep=time.sleep):
    if retries < 1:
        raise ValueError("retries must be >= 1")
    for attempt in range(retries):
        resp = http.get(url, headers=headers, params=params, timeout=60)
        if resp.status_code == 429 or resp.status_code >= 500:
            if attempt < retries - 1:
                wait = backoff * (attempt + 1)
                log.warning("GET %s -> HTTP %s, retry %d/%d in %.1fs",
                            url, resp.status_code, attempt + 1, retries - 1, wait)
                sleep(wait)
                continue
        if resp.status_code >= 400:
            log.error("GET %s -> HTTP %s", url, resp.status_code)
            resp.raise_for_status()
        return resp.json()


def fetch_window(since: dt.date, until: dt.date) -> tuple[dt.datetime, dt.datetime]:
    cutoff = dt.datetime(since.year, since.month, since.day, tzinfo=dt.timezone.utc)
    end_excl = (dt.datetime(until.year, until.month, until.day, tzinfo=dt.timezone.utc)
                + dt.timedelta(days=1))
    return cutoff, end_excl


def _strip_prefix(ref: str) -> str:
    ref = ref or ""
    return ref[len("refs/heads/"):] if ref.startswith("refs/heads/") else ref


def before_end(value, end_excl: dt.datetime) -> bool:
    if not value:
        return True
    return dt.datetime.fromisoformat(value.replace("Z", "+00:00")) < end_excl


def github_list(http, url, headers, params=None) -> list:
    items = []
    page = 1
    while True:
        batch = request_json(http, url, headers=headers,
                             params={**(params or {}), "per_page": 100, "page": page})
        if not batch:
            break
        items.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    return items


def jira_comments(http, url, headers=None) -> list:
    out = []
    start = 0
    while True:
        payload = request_json(http, url, headers=headers,
                               params={"startAt": start, "maxResults": 100})
        batch = payload.get("comments") or []
        out.extend(batch)
        start += len(batch)
        if not batch or start >= payload.get("total", 0):
            break
    return out


def _jira_text(body):
    if isinstance(body, str) or body is None:
        return body or ""
    if isinstance(body, dict):
        parts = []
        if body.get("type") == "text":
            parts.append(body.get("text", ""))
        for node in body.get("content") or []:
            parts.append(_jira_text(node))
        return "".join(parts)
    if isinstance(body, list):
        return "".join(_jira_text(node) for node in body)
    return str(body)


# ---- mappers: API object -> normalized schema record ----

def map_github_pr(raw: dict, repo: str, detail: dict | None = None) -> dict:
    detail = detail or {}
    return {
        "source": "github", "repo": repo, "number": raw.get("number"),
        "title": raw.get("title"), "description": raw.get("body"),
        "branch": (raw.get("head") or {}).get("ref"),
        "author": (raw.get("user") or {}).get("login"),
        "state": raw.get("state"),
        "created": raw.get("created_at"), "merged_at": raw.get("merged_at"),
        "closed_at": raw.get("closed_at"),
        "reviewers": [r.get("login") for r in raw.get("requested_reviewers") or []],
        "files_changed": detail.get("changed_files"),
        "additions": detail.get("additions"), "deletions": detail.get("deletions"),
        "commits_count": detail.get("commits"),
    }


def map_github_comment(raw: dict, repo: str, pr_number: int, kind: str) -> dict:
    return {
        "source": "github", "repo": repo, "pr_number": pr_number, "kind": kind,
        "author": (raw.get("user") or {}).get("login"),
        "created": raw.get("created_at") or raw.get("submitted_at"),
        "file_path": raw.get("path") if kind == "review_comment" else None,
        "body": raw.get("body") or "",
    }


def map_azure_pr(raw: dict, repo: str) -> dict:
    status = raw.get("status")
    state = {"completed": "merged", "abandoned": "closed"}.get(status, "open")
    closed = raw.get("closedDate")
    return {
        "source": "azure", "repo": repo, "number": raw.get("pullRequestId"),
        "title": raw.get("title"), "description": raw.get("description"),
        "branch": _strip_prefix(raw.get("sourceRefName")),
        "author": (raw.get("createdBy") or {}).get("uniqueName"),
        "state": state,
        "created": raw.get("creationDate"), "merged_at": closed if state == "merged" else None,
        "closed_at": closed,
        "reviewers": [r.get("uniqueName") for r in raw.get("reviewers") or []],
        "files_changed": None, "additions": None, "deletions": None, "commits_count": None,
    }


def map_azure_comment(raw: dict, repo: str, pr_number: int) -> dict:
    return {
        "source": "azure", "repo": repo, "pr_number": pr_number, "kind": "review_comment",
        "author": (raw.get("author") or {}).get("uniqueName"),
        "created": raw.get("publishedDate"),
        "file_path": raw.get("file_path"),
        "body": raw.get("content") or "",
    }


# Backlog: 3 = Resolved, 4 = Closed (default workflow)
BACKLOG_DONE_STATUS_IDS = {3, 4}


def map_backlog_issue(raw: dict, project: str) -> dict:
    status = raw.get("status") or {}
    status_id = status.get("id")
    category = "done" if status_id in BACKLOG_DONE_STATUS_IDS else "open"
    return {
        "source": "backlog", "key": raw.get("issueKey"), "project": project,
        "title": raw.get("summary"), "status": status.get("name"),
        "status_category": category, "type": (raw.get("issueType") or {}).get("name"),
        "priority": (raw.get("priority") or {}).get("name"),
        "points": raw.get("estimatedHours"),
        "created": raw.get("created"), "updated": raw.get("updated"),
        "closed": raw.get("updated") if category == "done" else None,
        "assignee": (raw.get("assignee") or {}).get("name"),
        "reporter": (raw.get("createdUser") or {}).get("name"),
        "labels": [c.get("name") for c in raw.get("category") or []],
    }


def map_backlog_comment(raw: dict, issue_key: str) -> dict:
    return {
        "source": "backlog", "ticket_key": issue_key,
        "author": (raw.get("createdUser") or {}).get("name"),
        "created": raw.get("created"),
        "body": raw.get("content") or "",
    }


def map_jira_issue(raw: dict, story_points_field: str | None) -> dict:
    fields = raw.get("fields") or {}
    status = fields.get("status") or {}
    return {
        "source": "jira", "key": raw.get("key"),
        "project": (fields.get("project") or {}).get("key"),
        "title": fields.get("summary"),
        "status": status.get("name"),
        "status_category": "done" if ((status.get("statusCategory") or {}).get("key") == "done") else "open",
        "type": (fields.get("issuetype") or {}).get("name"),
        "priority": (fields.get("priority") or {}).get("name"),
        "points": fields.get(story_points_field) if story_points_field else None,
        "created": fields.get("created"), "updated": fields.get("updated"),
        "closed": fields.get("resolutiondate"),
        "assignee": (fields.get("assignee") or {}).get("displayName"),
        "reporter": (fields.get("reporter") or {}).get("displayName"),
        "labels": fields.get("labels") or [],
    }


def map_jira_comment(raw: dict, issue_key: str) -> dict:
    return {
        "source": "jira", "ticket_key": issue_key,
        "author": (raw.get("author") or {}).get("displayName"),
        "created": raw.get("created"),
        "body": _jira_text(raw.get("body")),
    }


# ---- connectors ----

def _parse_ts(value: str | None) -> dt.datetime | None:
    if not value:
        return None
    return dt.datetime.fromisoformat(value.replace("Z", "+00:00"))


def _basic_auth(user: str, secret: str) -> str:
    token = base64.b64encode(f"{user}:{secret}".encode()).decode()
    return f"Basic {token}"


def fetch_github(repos, since: dt.date, until: dt.date, token: str, *,
                 orgs=(), authors=None, http=None) -> dict:
    http = http or requests.Session()
    base = "https://api.github.com"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
    }
    cutoff, end_excl = fetch_window(since, until)
    if authors is not None:
        authors = {a.casefold() for a in authors}
    prs, comments = [], []
    repo_list = list(repos or [])
    if "*" in repo_list:
        if not orgs:
            raise ValueError("GITHUB_ORG is required when github.repos is '*' or omitted")
        for org in orgs:
            for item in github_list(
                http, f"{base}/orgs/{org}/repos", headers,
                {"type": "all", "sort": "full_name"},
            ):
                if item.get("full_name"):
                    repo_list.append(item["full_name"])
    targets, seen_repos = [], set()
    for repo in repo_list:
        if repo != "*" and repo not in seen_repos:
            seen_repos.add(repo)
            targets.append(repo)
    log.info("github: fetching %d repo(s) %s..%s", len(targets), since, until)
    for repo in targets:
        seen = set()
        before_prs, before_comments = len(prs), len(comments)

        def add_pr(raw):
            n = raw.get("number")
            if n in seen or not before_end(raw.get("created_at"), end_excl):
                return
            seen.add(n)
            if authors is not None:
                login = ((raw.get("user") or {}).get("login") or "").casefold()
                if login not in authors:
                    return
            detail = request_json(http, f"{base}/repos/{repo}/pulls/{n}", headers=headers)
            prs.append(map_github_pr(raw, repo, detail))
            for kind, sub, extra in (
                ("review_comment", "pulls", "comments"),
                ("review_summary", "pulls", "reviews"),
                ("issue_comment", "issues", "comments"),
            ):
                url = f"{base}/repos/{repo}/{sub}/{n}/{extra}"
                for c in github_list(http, url, headers):
                    created = c.get("created_at") or c.get("submitted_at")
                    if before_end(created, end_excl):
                        comments.append(map_github_comment(c, repo, n, kind))

        page = 1
        while True:
            raw_prs = request_json(
                http, f"{base}/repos/{repo}/pulls", headers=headers,
                params={"state": "all", "sort": "updated", "direction": "desc",
                        "per_page": 100, "page": page},
            )
            if not raw_prs:
                break
            stop = False
            for raw in raw_prs:
                updated = _parse_ts(raw.get("updated_at"))
                if updated and updated < cutoff and raw.get("state") != "open":
                    stop = True
                    continue
                add_pr(raw)
            if stop or len(raw_prs) < 100:
                break
            page += 1

        # PRs still open that were not updated within the window
        for raw in github_list(
            http, f"{base}/repos/{repo}/pulls", headers,
            {"state": "open", "sort": "updated", "direction": "desc"},
        ):
            add_pr(raw)
        log.info("github: %s -> %d PR(s), %d comment(s)",
                 repo, len(prs) - before_prs, len(comments) - before_comments)
    return {"prs": prs, "pr_comments": comments}


def _split_env(value: str) -> list[str]:
    return [v.strip() for v in (value or "").split(",") if v.strip()]


def _member_ids(team_cfg: dict, kind: str) -> set[str]:
    """Casefolded member identities (github login / azure uniqueName) of a team."""
    return {
        str(m[kind]).strip().casefold()
        for m in team_cfg.get("members") or []
        if isinstance(m, dict) and m.get(kind)
    }


def fetch_azure(repos, since: dt.date, until: dt.date, org: str,
                projects, pat: str, *, authors=None, http=None) -> dict:
    http = http or requests.Session()
    headers = {"Authorization": _basic_auth("", pat)}
    cutoff, end_excl = fetch_window(since, until)
    if authors is not None:
        authors = {a.casefold() for a in authors}
    if isinstance(projects, str):
        projects = _split_env(projects)
    prs, comments = [], []
    targets = []
    if "*" in (repos or []):
        # explicit wildcard: every repo in each project
        for project in projects:
            try:
                payload = request_json(
                    http,
                    f"https://dev.azure.com/{org}/{project}/_apis/git/repositories",
                    headers=headers, params={"api-version": "7.1"},
                )
            except requests.HTTPError as exc:
                resp = getattr(exc, "response", None)
                if resp is not None and resp.status_code == 404:
                    log.info("azure: project %s not found, skipping", project)
                    continue
                raise
            for item in payload.get("value") or []:
                name = item.get("name")
                if name and not item.get("isDisabled"):
                    targets.append((project, name))
    for spec in repos or []:
        if spec == "*":
            continue
        if "/" in spec:
            project, repo = spec.split("/", 1)
            targets.append((project, repo))
        else:
            targets.extend((project, spec) for project in projects)
    seen_targets = set()
    targets = [t for t in targets if not (t in seen_targets or seen_targets.add(t))]
    log.info("azure: fetching %d repo(s) %s..%s", len(targets), since, until)
    for project, repo in targets:
        identity = f"{project}/{repo}"
        before_prs, before_comments = len(prs), len(comments)
        base = f"https://dev.azure.com/{org}/{project}/_apis/git/repositories/{repo}"
        list_params = {"api-version": "7.1", "searchCriteria.status": "all",
                       "$top": 100, "$skip": 0}
        try:
            payload = request_json(
                http, f"{base}/pullrequests", headers=headers, params=list_params,
            )
        except requests.HTTPError as exc:
            resp = getattr(exc, "response", None)
            if resp is not None and resp.status_code == 404:
                log.info("azure: repo %s not found, skipping", identity)
                continue
            raise
        while True:
            batch = payload.get("value") or []
            for raw in batch:
                if authors is not None:
                    creator = ((raw.get("createdBy") or {}).get("uniqueName") or "").casefold()
                    if creator not in authors:
                        continue
                mapped = map_azure_pr(raw, identity)
                closed = _parse_ts(mapped["closed_at"])
                if mapped["state"] != "open" and closed and closed < cutoff:
                    continue
                if not before_end(mapped["created"], end_excl):
                    continue
                prs.append(mapped)
                pid = mapped["number"]
                threads = request_json(
                    http, f"{base}/pullrequests/{pid}/threads", headers=headers,
                    params={"api-version": "7.1"},
                ).get("value") or []
                for thread in threads:
                    file_path = (thread.get("threadContext") or {}).get("filePath")
                    for c in thread.get("comments") or []:
                        if not (c.get("content") or "").strip():
                            continue
                        if not before_end(c.get("publishedDate"), end_excl):
                            continue
                        comments.append(map_azure_comment(
                            {**c, "file_path": file_path}, identity, pid,
                        ))
            if len(batch) < 100:
                break
            list_params["$skip"] += 100
            payload = request_json(
                http, f"{base}/pullrequests", headers=headers, params=list_params,
            )
        log.info("azure: %s -> %d PR(s), %d comment(s)",
                 identity, len(prs) - before_prs, len(comments) - before_comments)
    return {"prs": prs, "pr_comments": comments}


def fetch_backlog(projects, keys, since: dt.date, until: dt.date, space: str, api_key: str,
                  *, http=None) -> dict:
    http = http or requests.Session()
    base = f"https://{space}.backlog.com/api/v2"
    project_ids = {}
    for key in projects:
        info = request_json(http, f"{base}/projects/{key}", params={"apiKey": api_key})
        project_ids[info["id"]] = info.get("projectKey", key)
    tickets, comments = [], []
    seen = set()
    _, end_excl = fetch_window(since, until)

    def add_issue(raw):
        key = raw.get("issueKey")
        if key in seen or not before_end(raw.get("created"), end_excl):
            return
        seen.add(key)
        project = project_ids.get(raw.get("projectId")) or (key.split("-")[0] if key else "")
        tickets.append(map_backlog_issue(raw, project))

    def scan_issues(params):
        offset = 0
        while True:
            batch = request_json(http, f"{base}/issues", params={
                "apiKey": api_key, "count": 100, "offset": offset, **params,
            })
            for raw in batch or []:
                add_issue(raw)
            if not batch or len(batch) < 100:
                break
            offset += 100

    log.info("backlog: %d project(s), %d ticket key(s) %s..%s",
             len(project_ids), len(keys), since, until)
    for pid in project_ids:
        scan_issues({"projectId[]": pid, "updatedSince": since.isoformat()})
        # still-open issues that were not updated within the window
        scan_issues({"projectId[]": pid, "statusId[]": [1, 2]})
        log.info("backlog: project %s -> %d ticket(s) so far",
                 project_ids[pid], len(tickets))

    for key in sorted(keys):
        if key in seen:
            continue
        try:
            add_issue(request_json(http, f"{base}/issues/{key}", params={"apiKey": api_key}))
        except requests.HTTPError as exc:
            log.warning("backlog: issue %s skipped: HTTP %s", key,
                        getattr(getattr(exc, "response", None), "status_code", None))
            continue

    log.info("backlog: fetching comments for %d ticket(s)", len(seen))
    for ticket_key in sorted(seen):
        offset = 0
        while True:
            batch = request_json(http, f"{base}/issues/{ticket_key}/comments", params={
                "apiKey": api_key, "count": 100, "offset": offset,
            })
            for raw in batch or []:
                if before_end(raw.get("created"), end_excl):
                    comments.append(map_backlog_comment(raw, ticket_key))
            if not batch or len(batch) < 100:
                break
            offset += 100

    return {"tickets": tickets, "ticket_comments": comments}


def fetch_jira(projects, keys, since: dt.date, until: dt.date, base_url: str, email: str, token: str,
               story_points_field: str | None = None, *, http=None) -> dict:
    http = http or requests.Session()
    base = base_url.rstrip("/")
    headers = {"Authorization": _basic_auth(email, token), "Accept": "application/json"}
    sp_field = story_points_field or None
    tickets, comments = [], []
    seen = set()
    _, end_excl = fetch_window(since, until)

    def add_issue(raw):
        key = raw.get("key")
        if key in seen or not before_end((raw.get("fields") or {}).get("created"), end_excl):
            return
        seen.add(key)
        tickets.append(map_jira_issue(raw, sp_field))

    def run_search(jql):
        start = 0
        while True:
            payload = request_json(http, f"{base}/rest/api/3/search", headers=headers, params={
                "jql": jql, "startAt": start, "maxResults": 100, "fields": "*all",
            })
            batch = payload.get("issues") or []
            for raw in batch:
                add_issue(raw)
            start += len(batch)
            if not batch or start >= payload.get("total", 0):
                break

    log.info("jira: %d project(s), %d ticket key(s) %s..%s",
             len(projects), len(keys), since, until)
    if projects:
        project_list = ", ".join(projects)
        run_search(f'project in ({project_list}) AND updated >= "{since.isoformat()}"')
        # still-open issues that were not updated within the window
        run_search(f"project in ({project_list}) AND statusCategory != Done")
        log.info("jira: project search -> %d ticket(s) so far", len(tickets))

    for key in sorted(keys):
        if key in seen:
            continue
        try:
            add_issue(request_json(http, f"{base}/rest/api/3/issue/{key}", headers=headers))
        except requests.HTTPError as exc:
            log.warning("jira: issue %s skipped: HTTP %s", key,
                        getattr(getattr(exc, "response", None), "status_code", None))
            continue

    log.info("jira: fetching comments for %d ticket(s)", len(seen))
    for ticket_key in sorted(seen):
        for raw in jira_comments(
            http, f"{base}/rest/api/3/issue/{ticket_key}/comment", headers=headers,
        ):
            if before_end(raw.get("created"), end_excl):
                comments.append(map_jira_comment(raw, ticket_key))

    return {"tickets": tickets, "ticket_comments": comments}


def _pr_ticket_keys(prs, project_keys, cutoff: dt.datetime, end_excl: dt.datetime) -> set[str]:
    """Ticket keys mentioned by PRs created or merged within [cutoff, end_excl)."""
    out = set()
    for pr in prs:
        active = False
        for field in ("created", "merged_at"):
            ts = _parse_ts(pr.get(field))
            if ts is not None and cutoff <= ts < end_excl:
                active = True
                break
        if not active:
            continue
        for field in ("title", "description", "branch"):
            out |= extract_ticket_keys(pr.get(field), project_keys)
    return out


def main(argv=None):
    today = dt.date.today()
    parser = argparse.ArgumentParser(
        description="Fetch PRs and tickets into data/raw/<team>/*.json", allow_abbrev=False,
    )
    parser.add_argument("--from", dest="from_date", type=dt.date.fromisoformat,
                        default=dt.date(today.year, 1, 1))
    parser.add_argument("--to", dest="to_date", type=dt.date.fromisoformat, default=today)
    parser.add_argument("--sources", default="azure,github,backlog,jira")
    parser.add_argument("--out", default="data/raw")
    parser.add_argument("--teams", default="teams.yml")
    parser.add_argument("--teams-dir", default="teams")
    parser.add_argument("--team", default=None,
                        help="Comma-separated team names to fetch (default: all teams)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s",
                        datefmt="%H:%M:%S")

    teams = load_teams(args.teams)
    if args.team:
        wanted = _split_env(args.team)
        unknown = [t for t in wanted if t not in teams]
        if unknown:
            parser.error(f"unknown team(s): {', '.join(unknown)}")
        teams = {name: teams[name] for name in wanted}
    out_dir = Path(args.out)
    env = resolve_env()
    requested = [s.strip() for s in args.sources.split(",") if s.strip()]
    known = ("azure", "github", "backlog", "jira")
    unknown = [s for s in requested if s not in known]
    if unknown:
        parser.error(f"unknown source(s): {', '.join(unknown)}")
    pr_names = [s for s in requested if s in ("azure", "github")]
    ticket_names = [s for s in requested if s in ("backlog", "jira")]

    def fetch_team(team, cfg):
        sources_cfg = team_sources(cfg)
        azure_authors = _member_ids(cfg, "azure")
        github_authors = _member_ids(cfg, "github")
        months = months_between(args.from_date, args.to_date)
        ticket_keys = set()
        for keys in ticket_keys_by_month(team, months, teams_dir=args.teams_dir).values():
            ticket_keys |= keys
        team_dir = out_dir / team
        team_dir.mkdir(parents=True, exist_ok=True)
        log.info("team %s: sources=%s members(azure=%d,github=%d) window=%s..%s keys=%d",
                 team, ",".join(requested), len(azure_authors), len(github_authors),
                 args.from_date, args.to_date, len(ticket_keys))

        fetchers = {
            "azure": lambda: fetch_azure(
                sources_cfg["azure_repos"], args.from_date, args.to_date,
                env["AZURE_ORG"], _split_env(env["AZURE_PROJECT"]), env["AZURE_PAT"],
                authors=azure_authors,
            ),
            "github": lambda: fetch_github(
                sources_cfg["github_repos"], args.from_date, args.to_date, env["GITHUB_TOKEN"],
                orgs=_split_env(env.get("GITHUB_ORG", "")),
                authors=github_authors,
            ),
            "backlog": lambda: fetch_backlog(
                sources_cfg["backlog_projects"], ticket_keys, args.from_date, args.to_date,
                env["BACKLOG_SPACE"], env["BACKLOG_API_KEY"],
            ),
            "jira": lambda: fetch_jira(
                sources_cfg["jira_projects"], ticket_keys, args.from_date, args.to_date,
                env["JIRA_BASE_URL"], env["JIRA_EMAIL"], env["JIRA_API_TOKEN"],
                env.get("JIRA_STORY_POINTS_FIELD"),
            ),
        }

        def run(name):
            log.info("%s/%s: start", team, name)
            data = fetchers[name]()
            path = team_dir / f"{name}.json"
            path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            counts = ", ".join(f"{k}={len(v)}" for k, v in data.items())
            log.info("%s/%s: %s -> %s", team, name, counts, path)
            return data

        pr_data = {name: run(name) for name in pr_names}
        if ticket_names:
            cutoff, end_excl = fetch_window(args.from_date, args.to_date)
            project_keys = set()
            if "backlog" in ticket_names:
                project_keys |= set(sources_cfg["backlog_projects"])
            if "jira" in ticket_names:
                project_keys |= set(sources_cfg["jira_projects"])
            project_keys = sorted(project_keys)
            before_keys = len(ticket_keys)
            for data in pr_data.values():
                ticket_keys |= _pr_ticket_keys(
                    data.get("prs") or [], project_keys, cutoff, end_excl,
                )
            log.info("%s: ticket keys %d (+%d from PRs)",
                     team, len(ticket_keys), len(ticket_keys) - before_keys)
            for name in ticket_names:
                run(name)

    for team, cfg in teams.items():
        fetch_team(team, cfg)


if __name__ == "__main__":
    main()
