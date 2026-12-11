import json

import build
import translate
from test_build import NOW, item, site


def cache(root):
    return json.loads((root / "translations" / "ko.json").read_text(encoding="utf-8"))


def fake(titles):
    return [f"번역 {title}" for title in titles]


def test_translates_only_publishable_and_only_once(tmp_path):
    root = site(tmp_path, [item("Open", "https://x.test/1", "one"), item("Closed", "https://x.test/2", "two")])
    calls = []
    translate.update(root, lambda titles: calls.append(titles) or fake(titles))
    translate.update(root, lambda titles: calls.append(titles) or fake(titles))
    assert calls == [["one"]]
    assert cache(root) == {"https://x.test/1": {"title": "one", "ko": "번역 one"}}


def test_failure_keeps_existing_translations(tmp_path):
    root = site(tmp_path, [item("Open", "https://x.test/1", "one")])
    translate.update(root, fake)

    def broken(titles):
        raise OSError("quota")

    (root / "data" / "items.json").write_text(
        json.dumps({"collected_at": NOW.isoformat(), "items": [item("Open", "https://x.test/1", "one"), item("Open", "https://x.test/3", "three")]}),
        encoding="utf-8",
    )
    translate.update(root, broken)
    assert list(cache(root)) == ["https://x.test/1"]


def test_page_shows_translation_with_unchanged_original(tmp_path):
    root = site(tmp_path, [item("Open", "https://x.test/1", "Original headline")])
    translate.update(root, lambda titles: ["<b>한국어</b> 제목"])
    page = build.build(root, root / "dist", now=NOW).read_text(encoding="utf-8")
    assert "&lt;b&gt;한국어" in page and "Original headline" in page and "자동 번역" in page


def test_stale_translation_is_not_shown(tmp_path):
    root = site(tmp_path, [item("Open", "https://x.test/1", "New headline")])
    (root / "translations").mkdir()
    (root / "translations" / "ko.json").write_text(
        json.dumps({"https://x.test/1": {"title": "Old headline", "ko": "옛 번역"}}), encoding="utf-8"
    )
    assert "옛 번역" not in build.build(root, root / "dist", now=NOW).read_text(encoding="utf-8")


def test_parse_response_orders_by_id_and_rejects_bad_output():
    def response(rows):
        text = json.dumps({"translations": rows})
        return {"steps": [{"type": "thought"}, {"type": "model_output", "content": [{"type": "text", "text": text}]}]}

    assert translate.parse_response(response([{"id": 1, "ko": "둘"}, {"id": 0, "ko": "하나"}]), 2) == ["하나", "둘"]
    for rows in ([{"id": 0, "ko": "하나"}], [{"id": 0, "ko": "x" * 400}, {"id": 1, "ko": "둘"}], [{"id": 0, "ko": ""}, {"id": 1, "ko": "둘"}], [{"id": 0, "ko": "a"}, {"id": 1, "ko": "b"}, {"id": 0, "ko": "c"}]):
        try:
            translate.parse_response(response(rows), 2)
        except ValueError:
            continue
        raise AssertionError(rows)


def test_bad_batch_does_not_block_the_next_one(tmp_path):
    items = [item("Open", f"https://x.test/{i}", f"t{i}") for i in range(translate.BATCH + 1)]
    root = site(tmp_path, items)
    calls = []

    def first_fails(titles):
        calls.append(len(titles))
        if len(calls) == 1:
            raise ValueError("bad")
        return fake(titles)

    translate.update(root, first_fails)
    assert calls == [translate.BATCH, 1] and len(cache(root)) == 1
