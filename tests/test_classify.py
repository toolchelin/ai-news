import pytest

import build
from classify import classify
from test_build import NOW, item, site


@pytest.mark.parametrize("title, field, companies", [
    ("Nvidia’s stock gives back its Huang bump entirely", "반도체·인프라", ["NVIDIA"]),
    ("Senator Hawley introduces a data center moratorium bill", "정책·안전", []),
    ("Gemini in Chrome can now apply saved skills", "소프트웨어·도구", ["Google"]),
    ("AgentPhone raises $4.5M to give agents phone numbers", "투자·기업", []),
    ("Introducing MedGemma 2", "모델·연구", ["Google"]),
    ("삼성, HBM 반도체 증설", "반도체·인프라", ["삼성"]),
    ("A quiet metaphor", "기타", []),
])
def test_titles_get_a_field_and_companies(title, field, companies):
    got = classify(title)
    assert (got["field"], got["companies"]) == (field, companies)


def test_search_text_has_korean_names_and_other_words():
    search = classify("Nvidia ships a new GPU")["search"]
    assert "엔비디아" in search and "반도체" in search and "칩" in search


def test_news_page_carries_labels_for_filtering(tmp_path):
    root = site(tmp_path, [item("Open", "https://x.test/1", "Nvidia <b>chip</b> \"news\"")])
    page = build.build(root, root / "dist", now=NOW).read_text(encoding="utf-8")
    assert 'data-field="반도체·인프라"' in page and 'data-companies="NVIDIA"' in page
    assert 'class="finder"' in page and "<b>chip" not in page
