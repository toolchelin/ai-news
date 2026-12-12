import build
import digest


def test_counter_code_accepts_only_plain_codes():
    assert build.counter_code({"goatcounter": "toolchelin"}) == "toolchelin"
    for bad in ("", None, "a.b", 'x"><script>', "https://x.goatcounter.com"):
        assert build.counter_code({"goatcounter": bad}) == ""


def test_general_news_is_asked_for_only_when_the_day_is_empty(monkeypatch):
    seen = []
    monkeypatch.setattr(digest, "ask", lambda instruction, *rest: seen.append(instruction))
    monkeypatch.setattr(digest, "output_text", lambda response: '{"picks": []}')
    digest.gemini([], digest.PER_DAY, "k")
    digest.gemini([], digest.PER_DAY - 1, "k")
    assert [digest.FALLBACK in text for text in seen] == [True, False]


def test_at_most_one_general_item_survives(monkeypatch):
    general = '{"picks": [{"id": 0, "about_tool": false}, {"id": 1, "about_tool": false}]}'
    monkeypatch.setattr(digest, "ask", lambda *args: None)
    monkeypatch.setattr(digest, "output_text", lambda response: general)
    assert [p["id"] for p in digest.gemini([], digest.PER_DAY, "k")] == [0]
    assert digest.gemini([], digest.PER_DAY - 1, "k") == []
