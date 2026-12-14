from datetime import datetime, timezone

import build
import research

NOW = datetime(2026, 12, 12, tzinfo=timezone.utc)


def atom(*ids, day="2026-12-11"):
    entries = "".join(f'<entry><title>Paper {i} for language models</title><link href="https://arxiv.org/abs/{i}"/><published>{day}T00:00:00Z</published><summary>We study it.</summary></entry>' for i in ids)
    return f'<feed xmlns="http://www.w3.org/2005/Atom">{entries}</feed>'.encode(), ""


def setup(root):
    (root / "research.yaml").write_text(
        "days: 14\nper_group: 2\ngroups:\n  - {id: a, name: 가, arxiv: cs.CL}\n  - {id: b, name: 나, arxiv: cs.CV}\n", encoding="utf-8"
    )


def run(root, fetcher, translator=None):
    research.update(root, fetcher, translator, now=NOW, pause=lambda seconds: None)
    return research.load_research(root)


def test_groups_dedupes_limits_and_keeps_translations(tmp_path):
    setup(tmp_path)
    rows = run(tmp_path, lambda url: atom(1, 2, 3), lambda titles: [f"번역 {t}" for t in titles])
    assert [(r["group"], r["url"][-1]) for r in rows] == [("a", "3"), ("a", "2")]
    assert all(r["ko"] for r in rows)

    def broken(url):
        raise TimeoutError

    assert run(tmp_path, broken) == rows
    assert [g["name"] for g in build.research_groups(tmp_path)] == ["가"]
    assert [r["url"][-1] for r in build.research_groups(tmp_path, [rows[0]["url"]])[0]["rows"]] == ["2"]


def test_old_items_are_dropped(tmp_path):
    setup(tmp_path)
    assert run(tmp_path, lambda url: atom(1, day="2026-11-01")) == []


def test_revisions_of_one_paper_are_merged(tmp_path):
    setup(tmp_path)
    assert [r["url"] for r in run(tmp_path, lambda url: atom("7v1", "7v2"))] == ["https://arxiv.org/abs/7"]


def test_notes_are_written_once_and_abstracts_are_not_stored(tmp_path):
    setup(tmp_path)
    asked = []

    def explainer(papers):
        asked.extend(papers)
        return ["쉬운 요약" for _ in papers]

    for _ in range(2):
        research.update(tmp_path, lambda url: atom(1), now=NOW, pause=lambda s: None, explainer=explainer)
    rows = research.load_research(tmp_path)
    assert rows[0]["note"] == "쉬운 요약" and "abstract" not in rows[0]
    assert len(asked) == 1


def test_featured_paper_stays_after_it_falls_off_the_list(tmp_path):
    setup(tmp_path)
    run(tmp_path, lambda url: atom(1))
    path = tmp_path / "research.yaml"
    path.write_text(path.read_text(encoding="utf-8") + "featured: ['https://arxiv.org/abs/1']\n", encoding="utf-8")
    rows = run(tmp_path, lambda url: atom(2, 3, day="2026-12-12"))
    assert [r["url"][-1] for r in rows if r["group"] == "a"] == ["3", "2", "1"]
    assert [r["url"][-1] for r in build.featured_research(tmp_path, build.research_groups(tmp_path))] == ["1"]


def test_reel_title_is_used_for_featured_items_and_instagram_id_is_checked(tmp_path):
    setup(tmp_path)
    run(tmp_path, lambda url: atom(1))
    path = tmp_path / "research.yaml"
    path.write_text(path.read_text(encoding="utf-8") + "featured: ['https://arxiv.org/abs/1']\nreel_titles: {'https://arxiv.org/abs/1': '릴스 제목'}\n", encoding="utf-8")
    assert build.featured_research(tmp_path, build.research_groups(tmp_path))[0]["reel_title"] == "릴스 제목"
    assert build.instagram_id({"instagram": "toolchelin.kr"}) == "toolchelin.kr"
    for bad in ("", None, "a/b", 'x"><script>'):
        assert build.instagram_id({"instagram": bad}) == ""
