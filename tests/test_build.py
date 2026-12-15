import json
from datetime import datetime, timezone

import pytest

import build

SOURCES = [{"name": "Open", "publish": True}, {"name": "Closed", "publish": False}]


def item(source, url, title="t", published="2026-12-09T15:30:00+00:00"):
    return {"title": title, "url": url, "source": source, "published": published, "lang": "en"}


def site(tmp_path, items, picks=()):
    (tmp_path / "data").mkdir()
    (tmp_path / "picks").mkdir()
    (tmp_path / "data" / "items.json").write_text(
        json.dumps({"collected_at": "2026-12-09T22:17:00+00:00", "items": items}), encoding="utf-8"
    )
    (tmp_path / "feeds.yaml").write_text(json.dumps({"sources": SOURCES}), encoding="utf-8")
    (tmp_path / "site.yaml").write_text("name: 테스트\ntagline: 소개\ncontact: ''\n", encoding="utf-8")
    for index, pick in enumerate(picks):
        (tmp_path / "picks" / f"{index}.yaml").write_text(json.dumps(pick), encoding="utf-8")
    return tmp_path


def pick(**extra):
    return {
        "title": "고른 제목",
        "summary": "요약",
        "url": "https://a.test/p",
        "source": "출처",
        "date": "2026-12-09",
        "price": "무료",
        "use": "과제",
        **extra,
    }


NOW = datetime(2026, 12, 10, tzinfo=timezone.utc)


def render(root, **kwargs):
    kwargs.setdefault("now", NOW)
    return build.build(root, root / "dist", **kwargs).read_text(encoding="utf-8")


def test_only_publishable_sources_are_listed(tmp_path):
    page = render(site(tmp_path, [item("Closed", "https://x.test/1", "숨김"), item("Open", "https://x.test/1", "보임")]))
    assert "보임" in page and "숨김" not in page


def test_duplicate_urls_are_listed_once(tmp_path):
    page = render(site(tmp_path, [item("Open", "https://x.test/1"), item("Open", "https://x.test/1")]))
    assert page.count('<li data-item') == 1


def test_external_text_is_escaped_and_bad_links_dropped(tmp_path):
    page = render(site(tmp_path, [item("Open", "https://x.test/1", "<script>x</script>"), item("Open", "javascript:1")]))
    assert "<script>x" not in page and "javascript:" not in page


def test_times_are_shown_in_korea_time(tmp_path):
    page = render(site(tmp_path, [item("Open", "https://x.test/1")]))
    assert "12월 10일" in page and "12월 10일 07:17" in page


def test_drafts_are_hidden_unless_requested(tmp_path):
    root = site(tmp_path, [], [pick(draft=True)])
    assert "고른 제목" not in render(root)
    render(root, drafts=True)
    assert "고른 제목" in (root / "dist" / "picks.html").read_text(encoding="utf-8")


@pytest.mark.parametrize("broken", [{"url": "javascript:1"}, {"title": ""}, {"price": "공짜"}])
def test_invalid_pick_stops_the_build(tmp_path, broken):
    with pytest.raises(ValueError):
        render(site(tmp_path, [], [pick(**broken)]))


def test_items_older_than_a_week_are_not_listed(tmp_path):
    page = render(site(tmp_path, [item("Open", "https://x.test/1", "지난뉴스", "2026-11-01T00:00:00+00:00")]))
    assert "지난뉴스" not in page


@pytest.mark.parametrize("broken", [{"tried": "false"}, {"draft": "false"}])
def test_quoted_boolean_stops_the_build(tmp_path, broken):
    with pytest.raises(ValueError):
        render(site(tmp_path, [], [pick(**broken)]))


def test_news_has_one_selectable_group_per_korean_date(tmp_path):
    items = [
        item("Open", "https://x.test/1", published="2026-12-09T15:30:00+00:00"),
        item("Open", "https://x.test/2", published="2026-12-09T14:00:00+00:00"),
    ]
    page = render(site(tmp_path, items))
    for day in ("d-2026-12-10", "d-2026-12-09"):
        assert f'href="#{day}"' in page and f'id="{day}"' in page


def test_evidence_images_are_shown_and_copied(tmp_path):
    root = site(tmp_path, [], [pick(tried=True, evidence=[{"image": "shot.png", "caption": "내가 해본 화면"}])])
    (root / "picks" / "img").mkdir()
    (root / "picks" / "img" / "shot.png").write_bytes(b"png")
    (root / "picks" / "img" / "unused.png").write_bytes(b"png")
    render(root)
    page = (root / "dist" / "picks.html").read_text(encoding="utf-8")
    assert 'src="evidence/shot.png"' in page and "내가 해본 화면" in page
    assert [path.name for path in (root / "dist" / "evidence").iterdir()] == ["shot.png"]


@pytest.mark.parametrize(
    "entry",
    [{"image": "none.png", "caption": "c"}, {"image": "../site.yaml", "caption": "c"}, {"image": "a.svg", "caption": "c"}, "a.png"],
)
def test_bad_evidence_stops_the_build(tmp_path, entry):
    with pytest.raises(ValueError):
        render(site(tmp_path, [], [pick(tried=True, evidence=[entry])]))


def test_brand_icon_is_linked_and_copied(tmp_path):
    root = site(tmp_path, [])
    page = render(root)
    assert 'rel="icon"' in page and "툴슐랭" in page and (root / "dist" / "icon.svg").is_file()


def with_board(root, url, key):
    (root / "site.yaml").write_text(
        json.dumps({"name": "n", "tagline": "t", "board": {"url": url, "key": key}}), encoding="utf-8"
    )
    return root


def test_board_is_off_until_configured(tmp_path):
    root = site(tmp_path, [])
    assert "board.html" not in render(root) and not (root / "dist" / "board.html").exists()


def test_board_page_is_built_with_public_key(tmp_path):
    root = with_board(site(tmp_path, []), "https://abc.supabase.co", "sb_publishable_x1")
    assert 'href="board.html"' in render(root)
    board = (root / "dist" / "board.html").read_text(encoding="utf-8")
    assert "sb_publishable_x1" in board and "connect-src https://abc.supabase.co;" in board and "innerHTML" not in board


@pytest.mark.parametrize(
    "url, key",
    [
        ("https://abc.supabase.co", "sb_secret_x1"),
        ("https://abc.supabase.co", "eyJhbGciOi.legacy"),
        ("https://evil.test", "sb_publishable_x1"),
    ],
)
def test_secret_key_or_foreign_url_stops_the_build(tmp_path, url, key):
    with pytest.raises(ValueError):
        render(with_board(site(tmp_path, []), url, key))


def test_picks_have_their_own_page_and_news_page_only_links_to_it(tmp_path):
    root = site(tmp_path, [item("Open", "https://x.test/1")], [pick()])
    page = render(root)
    # 첫 화면에는 제목만 나오고(최신 툴 열), 설명·쓰임새·원문 주소는 툴 페이지에만 있다
    assert 'href="picks.html"' in page and "고른 제목" in page
    assert "https://a.test/p" not in page and "과제" not in page
    assert "고른 제목" in (root / "dist" / "picks.html").read_text(encoding="utf-8")


def test_instagram_link_is_shown_and_other_addresses_stop_the_build(tmp_path):
    link = "https://www.instagram.com/p/abc_-1/"
    root = site(tmp_path, [], [pick(insta=link)])
    render(root)
    page = (root / "dist" / "picks.html").read_text(encoding="utf-8")
    assert link in page and "정보 정리" in page
    (tmp_path / "bad").mkdir()
    with pytest.raises(ValueError):
        render(site(tmp_path / "bad", [], [pick(insta="https://evil.test/p/x/")]))

