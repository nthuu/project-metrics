import re
from collections.abc import Iterable

import pandas as pd


def extract_ticket_keys(text: str, project_keys: Iterable[str]) -> set[str]:
    if not isinstance(text, str) or not text:
        return set()
    keys = sorted({k.strip().upper() for k in project_keys if k and k.strip()},
                  key=len, reverse=True)
    if not keys:
        return set()
    pattern = re.compile(
        r"(?<![A-Za-z0-9_])(" + "|".join(re.escape(k) for k in keys) + r")-(\d+)(?![A-Za-z0-9_])",
        re.IGNORECASE,
    )
    return {f"{m.group(1).upper()}-{m.group(2)}" for m in pattern.finditer(text)}


def attach_ticket_keys(prs: pd.DataFrame, project_keys: Iterable[str]) -> pd.DataFrame:
    keys = list(project_keys)
    out = prs.copy()

    def row_keys(row) -> list[str]:
        found = set()
        for col in ("title", "description", "branch"):
            found |= extract_ticket_keys(row.get(col), keys)
        return sorted(found)

    out["ticket_keys"] = out.apply(row_keys, axis=1) if len(out) else []
    return out


def link_prs_to_tickets(prs: pd.DataFrame, tickets: pd.DataFrame) -> pd.DataFrame:
    columns = ["ticket_key", "pr_source", "repo", "number"]
    if prs.empty or tickets.empty:
        return pd.DataFrame(columns=columns)
    exploded = prs.explode("ticket_keys").dropna(subset=["ticket_keys"])
    ticket_keys = set(tickets["key"])
    matched = exploded[exploded["ticket_keys"].isin(ticket_keys)].copy()
    out = pd.DataFrame({
        "ticket_key": matched["ticket_keys"],
        "pr_source": matched["source"],
        "repo": matched["repo"],
        "number": matched["number"],
    })
    return out[columns].reset_index(drop=True)
