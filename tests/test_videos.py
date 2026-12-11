import json

import build
import videos
from test_build import NOW, item, site

FEED = """<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom" xmlns:yt="http://www.youtube.com/xml/schemas/2015">
<entry><yt:videoId>abcdefghijk</yt:videoId><title>New &lt;b&gt;tool&lt;/b&gt;</title><published>2026-12-09T10:00:00+00:00</published></entry>
<entry><yt:videoId>badbadbadba</yt:videoId><title>x</title><published>yesterday</published></entry>
<entry><yt:videoId>bad"id</yt:videoId><title>x</title><published>2026-12-09T10:00:00+00:00</published></entry>
</feed>"""


def prepare(tmp_path):
    root = site(tmp_path, [item("Open", "https://x.test/1")])
    (root / "videos.yaml").write_text("channels:\n  - {name: A, id: UC1}\n", encoding="utf-8")
    return root


def test_stores_translated_titles_and_keeps_them_when_the_channel_fails(tmp_path):
    root = prepare(tmp_path)
    videos.update(root, lambda url: (FEED.encode(), url), lambda titles: ["새 도구"] * len(titles))
    first = videos.load_videos(root)
    assert [v["id"] for v in first] == ["abcdefghijk"] and first[0]["ko"] == "새 도구"

    def broken(url):
        raise OSError("down")

    videos.update(root, broken)
    assert videos.load_videos(root) == first


def test_video_page_and_menu_appear_only_with_videos(tmp_path):
    root = prepare(tmp_path)
    page = build.build(root, root / "dist", now=NOW).read_text(encoding="utf-8")
    assert "videos.html" not in page
    videos.update(root, lambda url: (FEED.encode(), url))
    page = build.build(root, root / "dist", now=NOW).read_text(encoding="utf-8")
    shown = (root / "dist" / "videos.html").read_text(encoding="utf-8")
    assert 'href="videos.html"' in page and 'data-id="abcdefghijk"' in shown and "<b>tool" not in shown
