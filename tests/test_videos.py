import json
from datetime import datetime, timezone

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


def test_old_videos_stay_after_they_leave_the_feed_and_since_cuts_the_rest(tmp_path):
    root = prepare(tmp_path)
    (root / "videos.yaml").write_text('since: "2026-11-01"\nchannels:\n  - {name: A, id: UC1}\n', encoding="utf-8")
    videos.update(root, lambda url: (FEED.encode(), url))
    newer = FEED.replace("abcdefghijk", "zzzzzzzzzzz").replace("2026-12-09", "2026-12-10")
    videos.update(root, lambda url: (newer.encode(), url))
    assert [v["id"] for v in videos.load_videos(root)] == ["zzzzzzzzzzz", "abcdefghijk"]
    videos.update(root, lambda url: (FEED.replace("abcdefghijk", "ooooooooooo").replace("2026-12-09", "2026-10-09").encode(), url))
    assert "ooooooooooo" not in [v["id"] for v in videos.load_videos(root)]


def test_this_month_is_split_by_week_and_older_months_are_whole():
    def row(day, field="기타"):
        return {"published": f"{day}T03:00:00+00:00", "field": field}

    rows = [row("2026-12-11"), row("2026-12-08", "모델·연구"), row("2026-12-02"), row("2026-12-01"), row("2026-11-30"), row("2026-11-03")]
    periods = build.video_periods(rows, datetime(2026, 12, 11, tzinfo=timezone.utc))
    assert [(p["label"], p["count"]) for p in periods] == [("이번 주", 2), ("지난 주", 2), ("11월", 2)]
    assert periods[1]["title"] == "지난 주 (12/1~12/6)"
    assert [field for field, _ in periods[0]["groups"]] == ["모델·연구", "기타"]


def test_interview_channels_keep_only_leader_videos(tmp_path):
    root = prepare(tmp_path)
    (root / "videos.yaml").write_text(
        "channels:\n  - {name: Talk, id: UC1, talks_only: true}\npeople:\n  - {name: Sam Altman, ko: 샘 올트먼}\n", encoding="utf-8")
    entry = "<entry><yt:videoId>{}</yt:videoId><title>{}</title><published>2026-12-09T10:00:00+00:00</published></entry>"
    feed = FEED.split("<entry>")[0] + entry.format("aaaaaaaaaaa", "A chat with Sam Altman") + entry.format(
        "bbbbbbbbbbb", "Cooking at home") + entry.format("ccccccccccc", "Sam Altman clip #shorts") + "</feed>"
    videos.update(root, lambda url: (feed.encode(), url))
    assert [(v["id"], v["speaker"]) for v in videos.load_videos(root)] == [("aaaaaaaaaaa", "샘 올트먼")]
    build.build(root, root / "dist", now=NOW)
    assert (root / "dist" / "videos.html").read_text(encoding="utf-8").count('class="lead-video"') == 1


def test_musk_videos_get_their_own_tab(tmp_path):
    root = prepare(tmp_path)
    (root / "videos.yaml").write_text(
        "channels:\n  - {name: News, id: UC1, talks_only: true}\npeople: []\n", encoding="utf-8")
    entry = "<entry><yt:videoId>{}</yt:videoId><title>{}</title><published>2026-12-09T10:00:00+00:00</published></entry>"
    feed = FEED.split("<entry>")[0] + entry.format("aaaaaaaaaaa", "Elon Musk on robots") + entry.format(
        "bbbbbbbbbbb", "Cooking with a musky sauce") + "</feed>"
    videos.update(root, lambda url: (feed.encode(), url))
    assert [v["id"] for v in videos.load_videos(root)] == ["aaaaaaaaaaa"]
    build.build(root, root / "dist", now=NOW)
    page = (root / "dist" / "videos.html").read_text(encoding="utf-8")
    assert 'id="d-musk"' in page and 'id="d-talks"' not in page

