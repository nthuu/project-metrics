import pandas as pd

from metrics.join import attach_ticket_keys, extract_ticket_keys, link_prs_to_tickets


def test_extract_from_various_texts():
    keys = ["PROJ", "ABC"]
    assert extract_ticket_keys("Fix login (PROJ-12)", keys) == {"PROJ-12"}
    assert extract_ticket_keys("proj-5-fix-branch", keys) == {"PROJ-5"}
    assert extract_ticket_keys("PROJ-1 and ABC-2 and PROJ-1", keys) == {"PROJ-1", "ABC-2"}
    assert extract_ticket_keys("XYZ-9 belongs to other team", keys) == set()
    assert extract_ticket_keys(None, keys) == set()


def test_extract_boundaries_and_non_string_inputs():
    keys = ["PRO", "PROJ"]
    assert extract_ticket_keys("PROJ-12abc", keys) == set()
    assert extract_ticket_keys("PROJ-12", keys) == {"PROJ-12"}
    assert extract_ticket_keys(pd.NA, keys) == set()
    assert extract_ticket_keys(float("nan"), keys) == set()
    assert extract_ticket_keys(123, keys) == set()


def test_attach_merges_title_description_branch():
    prs = pd.DataFrame([{
        "title": "PROJ-12 fix", "description": "See ABC-7", "branch": "proj-3-work",
    }])
    out = attach_ticket_keys(prs, ["PROJ", "ABC"])
    assert out.loc[0, "ticket_keys"] == ["ABC-7", "PROJ-12", "PROJ-3"]


def test_link_only_matching_tickets():
    prs = pd.DataFrame([
        {"source": "github", "repo": "o/r", "number": 1, "ticket_keys": ["PROJ-1", "OTHER-9"]},
        {"source": "github", "repo": "o/r", "number": 2, "ticket_keys": []},
    ])
    tickets = pd.DataFrame([{"key": "PROJ-1"}])
    links = link_prs_to_tickets(prs, tickets)
    assert list(links.columns) == ["ticket_key", "pr_source", "repo", "number"]
    assert links.to_dict("records") == [
        {"ticket_key": "PROJ-1", "pr_source": "github", "repo": "o/r", "number": 1}
    ]
