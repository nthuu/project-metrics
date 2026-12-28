import pandas as pd

from metrics.classify import classify_comment, is_bot, label_comments


def test_each_label_japanese_and_english():
    assert classify_comment("This is a blocker, cannot merge") == "blocker"
    assert classify_comment("ここは必須です。修正してください") == "blocker"
    assert classify_comment("There is a bug in this branch") == "major"
    assert classify_comment("バグがあります") == "major"
    assert classify_comment("Minor suggestion: rename") == "minor"
    assert classify_comment("軽微な改善提案です") == "minor"
    assert classify_comment("nit: typo here") == "nit"
    assert classify_comment("誤字があります") == "nit"
    assert classify_comment("Why did you change this?") == "question"
    assert classify_comment("なぜこうしたのですか") == "question"
    assert classify_comment("LGTM") == "praise"
    assert classify_comment("ありがとうございます") == "praise"


def test_ascii_keywords_use_word_boundary():
    assert classify_comment("This shows the diff clearly") == "unclassified"


def test_priority_blocker_beats_praise():
    assert classify_comment("LGTM but must fix the nil check") == "blocker"


def test_empty_or_emoji_only_returns_none():
    assert classify_comment("   ") is None
    assert classify_comment("👍") is None


def test_bot_detection_and_filter():
    assert is_bot("dependabot[bot]")
    assert is_bot("github-actions[bot]")
    assert not is_bot("alice")
    df = pd.DataFrame({
        "author": ["alice", "dependabot[bot]", "bob"],
        "body": ["must fix", "bug", "LGTM"],
    })
    out = label_comments(df)
    assert list(out["label"]) == ["blocker", "praise"]
    assert "dependabot[bot]" not in set(out["author"])


def test_label_comments_empty_frame():
    df = pd.DataFrame({
        "author": pd.Series(dtype=object),
        "body": pd.Series(dtype=object),
    })
    out = label_comments(df)
    assert out.empty and "label" in out.columns


def test_filter_comments_keeps_empty_non_bot_rows_without_label():
    from metrics.classify import filter_comments

    df = pd.DataFrame({
        "author": ["alice", "bob", "dependabot[bot]"],
        "body": ["must fix", "", "bug"],
    })
    out = filter_comments(df)
    assert list(out["author"]) == ["alice", "bob"]
    assert out["label"].iloc[0] == "blocker" and pd.isna(out["label"].iloc[1])


def test_filter_comments_uses_is_bot_column_when_present():
    from metrics.classify import filter_comments

    df = pd.DataFrame({
        "author": ["service-account", "alice"],
        "body": ["bug", "LGTM"],
        "is_bot": [True, False],
    })
    out = filter_comments(df)
    assert list(out["author"]) == ["alice"]


def test_classify_phase_each_phase_japanese_and_english():
    from metrics.classify import classify_phase

    cases = {
        "investigation": ["Please investigate the root cause", "調査結果を共有します"],
        "estimation": ["Need an estimate by Friday", "見積を更新しました"],
        "design": ["Update the API design", "設計書を確認してください"],
        "implementation": ["Implemented the change", "実装しました"],
        "test": ["unit test passed", "テスト完了です"],
        "release": ["ready for release", "本番デプロイの準備"],
    }
    for phase, bodies in cases.items():
        for body in bodies:
            assert classify_phase(body) == phase


def test_classify_phase_priority_unknown_and_empty():
    from metrics.classify import classify_phase

    assert classify_phase("テストの設計") == "design"  # design ưu tiên trước test
    assert classify_phase("Please take a look") == "unknown"
    assert classify_phase("   ") is None
    assert classify_phase("👍") is None


def test_filter_comments_adds_phase_independent_of_label():
    from metrics.classify import filter_comments

    df = pd.DataFrame({
        "author": ["alice", "bob", "carol"],
        "body": ["minor: design doc", "実装しました", ""],
    })
    out = filter_comments(df)
    assert list(out["label"][:2]) == ["minor", "unclassified"]
    assert list(out["phase"][:2]) == ["design", "implementation"]
    assert pd.isna(out["label"].iloc[2]) and pd.isna(out["phase"].iloc[2])
