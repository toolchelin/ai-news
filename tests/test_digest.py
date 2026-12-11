import json

import pytest

import build
import digest
from test_build import NOW, item, site


def entry(url, title="Tool ships", excerpt="A new API for developers."):
    return {**item("Open", url, title), "excerpt": excerpt}


def answer(*ids):
    return [{"id": index, "title": f"요약제목{index}", "summary": "요약 본문", "use": "개발할 때"} for index in ids]


def saved(root):
    return {path.stem: json.loads(path.read_text(encoding="utf-8")) for path in (root / "digests").glob("*.json")}


def test_stores_chosen_items_by_day_and_never_more_than_the_limit(tmp_path):
    root = site(tmp_path, [entry(f"https://x.test/{n}") for n in range(6)])
    digest.update(root, lambda rows, want: answer(*range(want)))
    (rows,) = saved(root).values()
    assert len(rows) == digest.PER_DAY and rows[0]["ko_title"] == "요약제목0"
    digest.update(root, lambda rows, want: pytest.fail("하루 한도를 채우면 다시 묻지 않는다"))


def test_withdrawn_items_are_removed(tmp_path):
    root = site(tmp_path, [entry("https://x.test/1")])
    digest.update(root, lambda rows, want: answer(0))
    (root / "site.yaml").write_text("name: n\ntagline: t\nhidden: ['https://x.test/1']\n", encoding="utf-8")
    digest.update(root, lambda rows, want: [])
    assert saved(root) == {}


@pytest.mark.parametrize(
    "picks",
    [answer(5), answer(0, 0), [{"id": 0, "title": "", "summary": "s", "use": "u"}], [{"id": 0}]],
)
def test_bad_answer_is_rejected(picks):
    with pytest.raises(ValueError):
        digest.validate(picks, count=2, want=2)


def test_failure_keeps_the_site_updating(tmp_path):
    root = site(tmp_path, [entry("https://x.test/1")])

    def broken(rows, want):
        raise OSError("down")

    digest.update(root, broken)
    assert saved(root) == {}


def test_page_shows_summary_with_automatic_label(tmp_path):
    root = site(tmp_path, [entry("https://x.test/1")])
    digest.update(root, lambda rows, want: answer(0))
    page = build.build(root, root / "dist", now=NOW).read_text(encoding="utf-8")
    assert "요약제목0" in page and "자동 요약" in page and "직접 써보지 않았어요" in page


def test_broken_file_does_not_stop_the_build(tmp_path):
    root = site(tmp_path, [entry("https://x.test/1")])
    (root / "digests").mkdir()
    (root / "digests" / "2026-12-10.json").write_text("[{", encoding="utf-8")
    assert "Tool ships" in build.build(root, root / "dist", now=NOW).read_text(encoding="utf-8")


def test_summary_of_a_corrected_headline_is_replaced(tmp_path):
    root = site(tmp_path, [entry("https://x.test/1")])
    digest.update(root, lambda rows, want: answer(0))
    data = json.loads((root / "data" / "items.json").read_text(encoding="utf-8"))
    data["items"][0]["title"] = "Corrected"
    (root / "data" / "items.json").write_text(json.dumps(data), encoding="utf-8")
    assert "요약제목0" not in build.build(root, root / "dist", now=NOW).read_text(encoding="utf-8")
    digest.update(root, lambda rows, want: answer(0))
    assert next(iter(saved(root).values()))[0]["original"] == "Corrected"
