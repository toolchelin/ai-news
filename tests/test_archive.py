import json
from datetime import datetime, timezone

import archive
import build
from test_build import item, pick, site

NOW = datetime(2027, 1, 20, tzinfo=timezone.utc)
OLD = "2026-12-09T15:30:00+00:00"


def stored(root, month):
    return json.loads((root / "archive" / f"{month}.json").read_text(encoding="utf-8"))


def test_only_publishable_items_are_archived_by_korean_month(tmp_path):
    root = site(
        tmp_path,
        [item("Open", "https://x.test/1", published="2026-11-30T16:00:00+00:00"), item("Closed", "https://x.test/2")],
    )
    archive.update(root)
    assert [entry["url"] for entry in stored(root, "2026-12")] == ["https://x.test/1"]
    assert not (root / "archive" / "2026-11.json").exists()


def test_archive_accumulates_without_duplicates_and_keeps_newest_title(tmp_path):
    root = site(tmp_path, [item("Open", "https://x.test/1", "처음"), item("Open", "https://x.test/2", "둘")])
    archive.update(root)
    (root / "data" / "items.json").write_text(
        json.dumps({"collected_at": OLD, "items": [item("Open", "https://x.test/1", "고침")]}), encoding="utf-8"
    )
    archive.update(root)
    assert sorted(entry["title"] for entry in stored(root, "2026-12")) == ["고침", "둘"]


def test_month_page_keeps_old_news_and_picks(tmp_path):
    root = site(tmp_path, [item("Open", "https://x.test/1", "옛뉴스")], [pick()])
    archive.update(root)
    (root / "data" / "items.json").write_text(json.dumps({"collected_at": OLD, "items": []}), encoding="utf-8")
    front = build.build(root, root / "dist", now=NOW).read_text(encoding="utf-8")
    month = (root / "dist" / "2026-12.html").read_text(encoding="utf-8")
    assert "옛뉴스" not in front and 'href="2026-12.html"' in front
    assert "옛뉴스" in month and "고른 제목" not in month and 'href="index.html"' in month


def test_source_turned_private_disappears_from_archive_pages(tmp_path):
    root = site(tmp_path, [item("Open", "https://x.test/1", "옛뉴스")])
    archive.update(root)
    (root / "feeds.yaml").write_text(json.dumps({"sources": [{"name": "Open", "publish": False}]}), encoding="utf-8")
    front = build.build(root, root / "dist", now=NOW).read_text(encoding="utf-8")
    assert "옛뉴스" not in front and not (root / "dist" / "2026-12.html").exists()


def test_hidden_url_is_removed_and_not_archived_again(tmp_path):
    root = site(tmp_path, [item("Open", "https://x.test/1", "삭제요청"), item("Open", "https://x.test/2", "남김")])
    archive.update(root)
    (root / "site.yaml").write_text(
        "name: 테스트\ntagline: 소개\ncontact: ''\nhidden: ['https://x.test/1']\n", encoding="utf-8"
    )
    archive.update(root)
    assert [entry["title"] for entry in stored(root, "2026-12")] == ["남김"]
    assert "삭제요청" not in build.build(root, root / "dist", now=NOW).parent.joinpath("2026-12.html").read_text(encoding="utf-8")


def test_source_turned_private_is_deleted_from_stored_files(tmp_path):
    root = site(tmp_path, [item("Open", "https://x.test/1")])
    archive.update(root)
    (root / "feeds.yaml").write_text(json.dumps({"sources": [{"name": "Open", "publish": False}]}), encoding="utf-8")
    archive.update(root)
    assert not (root / "archive" / "2026-12.json").exists()
