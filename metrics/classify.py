import re

import pandas as pd

LABELS = ["blocker", "major", "minor", "nit", "question", "praise", "unclassified"]

# Editable keyword table. Order of dict keys = priority (first matching label wins).
KEYWORDS: dict[str, list[str]] = {
    "blocker": [
        "blocker", "blocking", "must fix", "cannot merge", "can't merge", "do not merge",
        "ブロッカー", "必須", "致命的", "マージできない",
    ],
    "major": [
        "bug", "broken", "crash", "security", "incorrect", "wrong", "critical",
        "バグ", "不具合", "誤り", "間違い", "重大", "要修正",
    ],
    "minor": [
        "minor", "suggestion", "improvement", "could we", "could you", "nice to have",
        "軽微", "改善", "提案", "できれば",
    ],
    "nit": [
        "nit", "nitpick", "typo", "naming", "formatting", "style",
        "些細", "タイポ", "誤字", "表記", "スタイル",
    ],
    "question": [
        "?", "？", "why", "how", "clarify",
        "なぜ", "どうして", "確認", "質問",
    ],
    "praise": [
        "lgtm", "looks good", "nice", "thanks", "great",
        "ありがとう", "素晴らしい", "いいね",
    ],
}

BOT_NAMES: set[str] = {
    "dependabot[bot]", "dependabot", "github-actions[bot]", "azure-pipelines[bot]",
    "codecov[bot]", "renovate[bot]", "sonarcloud[bot]", "stale[bot]",
}


def is_bot(author: str) -> bool:
    name = (author or "").strip().lower()
    return name in BOT_NAMES or name.endswith("[bot]")


def _match(lower_text: str, keyword: str) -> bool:
    kw = keyword.lower()
    if kw.isascii() and re.fullmatch(r"[a-z0-9 ]+", kw):
        return re.search(rf"(?<![a-z0-9]){re.escape(kw)}(?![a-z0-9])", lower_text) is not None
    return kw in lower_text


def classify_comment(body: str) -> str | None:
    text = body or ""
    if not re.search(r"\w", text):
        return None
    lower = text.lower()
    for label, keywords in KEYWORDS.items():
        if any(_match(lower, kw) for kw in keywords):
            return label
    return "unclassified"


def filter_comments(df: pd.DataFrame) -> pd.DataFrame:
    """Drop bot comments and label the rest; empty/emoji bodies keep the row with label None."""
    if df.empty:
        out = df.copy()
        out["label"] = pd.Series(dtype="object")
        return out
    if "is_bot" in df.columns:
        keep = ~df["is_bot"].fillna(False).astype(bool)
    else:
        keep = ~df["author"].fillna("").map(is_bot)
    out = df[keep].copy()
    out["label"] = out["body"].fillna("").map(classify_comment)
    return out.reset_index(drop=True)


def label_comments(df: pd.DataFrame) -> pd.DataFrame:
    out = filter_comments(df)
    return out[out["label"].notna()].reset_index(drop=True)
