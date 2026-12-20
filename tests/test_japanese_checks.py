from core.japanese_checks import check_letter

GOOD = ("拝啓　時下ますますご清栄のこととお慶び申し上げます。突然のご連絡にて失礼いたします。"
        "弊社の商品をご紹介させていただきたく、ご連絡いたしました。何卒よろしくお願い申し上げます。敬具")


def codes(body, **kw):
    return {i.code for i in check_letter(body, **kw)}


def test_clean_formal_letter_passes():
    assert check_letter(GOOD) == []


def test_invented_relationship_is_a_hard_fail():
    issues = check_letter("先日はお世話になりました。" + GOOD)
    assert any(i.code == "invented_relationship" and i.level == "fail" for i in issues)


def test_structure_register_and_language_warnings():
    assert "haikei_keigu" in codes(GOOD.replace("敬具", ""))
    assert "casual_register" in codes(GOOD + "これは良い商品だ。")
    assert "english_left" in codes(GOOD + " We would love to discuss this with you soon.")
    assert "not_japanese" in codes("Hello, this letter is mostly English text 拝啓 敬具")
    assert "too_long" in codes(GOOD * 8)
    assert "unconfirmed_commitment" in codes(GOOD + "価格は1,200円です。")


def test_names_and_placeholders_do_not_trigger_false_alarms():
    body = GOOD + "「Raw Carpathian Acacia Honey Gift Box」を【要確認：Sender name and title here】がご案内します。"
    assert codes(body, allowed_names=("Raw Carpathian Acacia Honey Gift Box",)) == set()


def test_approval_is_blocked_by_an_invented_relationship(tmp_path, monkeypatch):
    import importlib

    from fastapi.testclient import TestClient
    monkeypatch.setenv("JRA_MODE", "mock")
    monkeypatch.setenv("LOCAL_STORE_PATH", str(tmp_path / "jc.json"))
    from core import config
    config.get_settings.cache_clear()
    import apps.api.main as main
    importlib.reload(main)
    client = TestClient(main.app)
    p = client.post("/demo").json()["proposals"][0]
    body = "先日はお世話になりました。" + GOOD
    r = client.post(f"/proposals/{p['id']}/approve", json={"approved_by": "founder", "body_ja": body})
    assert r.status_code == 422 and "prior relationship" in r.json()["detail"]


def test_seed_validator_catches_bad_entries():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    from validate_seeds import validate_structure
    problems = validate_structure({"prospects": [
        {"name": "A", "url": "https://a.example.jp/"},
        {"name": "A2", "url": "https://a.example.jp/other"},
        {"name": "B", "url": "http://b.example.jp/"},
        {"name": "", "url": "https://c.example.jp/", "channel_type": "wholesaler"},
    ]})
    joined = " ".join(problems)
    assert "duplicate domain" in joined and "https://" in joined and "missing name" in joined and "channel_type" in joined
    assert validate_structure({"prospects": [{"name": "Ok", "url": "https://ok.example.jp/"}]}) == []
