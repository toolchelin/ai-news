import pytest

import build


def write(tmp_path, body):
    (tmp_path / "mine.yaml").write_text(body, encoding="utf-8")


def test_empty_or_missing_file_gives_no_cards(tmp_path):
    assert build.own_videos(tmp_path) == []
    write(tmp_path, "items: []\n")
    assert build.own_videos(tmp_path) == []


def test_own_videos_keep_order_labels_and_limit(tmp_path):
    items = "".join(
        f"  - title: 영상 {n}\n    youtube: https://www.youtube.com/watch?v=aaaaaaaaaa{n}\n    reel: https://www.instagram.com/reel/x{n}/\n" for n in range(8)
    )
    write(tmp_path, "items:\n" + items)
    rows = build.own_videos(tmp_path)
    assert [r["title"] for r in rows] == [f"영상 {n}" for n in range(6)]
    assert [l["label"] for l in rows[0]["links"]] == ["유튜브에서 보기", "인스타 릴스로 보기"]


def test_items_without_title_or_links_are_skipped(tmp_path):
    write(tmp_path, "items:\n  - {title: 제목만}\n  - {youtube: 'https://youtu.be/abcdefghijk'}\n")
    assert build.own_videos(tmp_path) == []


@pytest.mark.parametrize("url", ["http://youtu.be/abcdefghijk", "https://evil.example/watch?v=1", "javascript:alert(1)"])
def test_unsafe_or_foreign_addresses_are_rejected(tmp_path, url):
    write(tmp_path, f"items:\n  - {{title: 나쁜 주소, youtube: '{url}'}}\n")
    with pytest.raises(ValueError):
        build.own_videos(tmp_path)


def test_reel_address_must_be_instagram(tmp_path):
    write(tmp_path, "items:\n  - {title: 잘못, reel: 'https://youtu.be/abcdefghijk'}\n")
    with pytest.raises(ValueError):
        build.own_videos(tmp_path)
