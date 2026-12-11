import gzip
from datetime import datetime, timedelta, timezone

import pytest

import collect

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)


def rss(*entries):
    body = "".join(
        f"<item><title>{title}</title><link>{link}</link>"
        f"<pubDate>{date.strftime('%a, %d %b %Y %H:%M:%S +0000')}</pubDate></item>"
        for title, link, date in entries
    )
    return f'<?xml version="1.0"?><rss version="2.0"><channel>{body}</channel></rss>'.encode()


def source(name="A", **extra):
    return {"name": name, "url": f"https://{name.lower()}.test/feed", "category": "news", "lang": "en", **extra}


def ago(days):
    return NOW - timedelta(days=days)


def fetcher(feeds):
    def fetch(url):
        result = feeds[url]
        if isinstance(result, Exception):
            raise result
        return result, url

    return fetch


def test_normalize_url_drops_tracking_and_fragment():
    assert (
        collect.normalize_url("HTTPS://Example.com/a/?utm_source=x&id=1#top")
        == "https://example.com/a/?id=1#top"
    )


@pytest.mark.parametrize("url", ["javascript:alert(1)", "ftp://x.test/a", "", "/relative", "https://:443/story"])
def test_normalize_url_rejects_non_web_links(url):
    assert collect.normalize_url(url) is None


def test_parse_keeps_only_listed_fields_and_strips_markup():
    data = rss(("&lt;b&gt;New&lt;/b&gt; model", "https://a.test/1", ago(1)))
    assert collect.parse_feed(data, source(), NOW) == [
        {
            "title": "New model",
            "url": "https://a.test/1",
            "source": "A",
            "category": "news",
            "lang": "en",
            "published": ago(1).isoformat(),
            "excerpt": "",
        }
    ]


def test_parse_drops_old_and_future_items_and_limits_to_newest_ten():
    entries = [(f"t{i}", f"https://a.test/{i}", NOW - timedelta(hours=i)) for i in range(32)]
    entries += [("old", "https://a.test/old", ago(8)), ("future", "https://a.test/f", ago(-3))]
    titles = [item["title"] for item in collect.parse_feed(rss(*entries), source(), NOW)]
    assert titles == [f"t{i}" for i in range(30)]


def test_parse_filters_general_feed_by_ai_keyword():
    data = rss(
        ("AI가 바꾸는 일", "https://a.test/1", ago(1)),
        ("Claude 업데이트", "https://a.test/2", ago(1)),
        ("MAIL server tips", "https://a.test/3", ago(1)),
    )
    items = collect.parse_feed(data, source(ai_only=True), NOW)
    assert {item["url"] for item in items} == {"https://a.test/1", "https://a.test/2"}


def test_parse_rejects_response_that_is_not_a_feed():
    with pytest.raises(ValueError):
        collect.parse_feed(b"<html><body>blocked</body></html>", source(), NOW)


def test_collect_keeps_same_url_per_source_for_publish_filter():
    a, b = source("A"), source("B")
    feeds = {
        a["url"]: rss(("x", "https://same.test/1?utm_medium=a", ago(1))),
        b["url"]: rss(("x", "https://same.test/1", ago(1))),
    }
    assert len(collect.collect([a, b], {}, fetcher(feeds), NOW)["items"]) == 2


def test_collect_keeps_previous_items_of_failed_source_within_window():
    a, b = source("A"), source("B")
    previous = {
        "items": [
            {"title": "kept", "url": "https://b.test/1", "source": "B", "published": ago(2).isoformat()},
            {"title": "expired", "url": "https://b.test/2", "source": "B", "published": ago(9).isoformat()},
        ]
    }
    feeds = {a["url"]: rss(("new", "https://a.test/1", ago(1))), b["url"]: TimeoutError("slow")}
    result = collect.collect([a, b], previous, fetcher(feeds), NOW)
    assert [item["title"] for item in result["items"]] == ["new", "kept"]
    assert result["failed"] == ["B"]


def test_collect_raises_when_every_source_fails():
    a = source("A")
    with pytest.raises(collect.AllSourcesFailed):
        collect.collect([a], {}, fetcher({a["url"]: OSError("down")}), NOW)


def test_collect_skips_disabled_source():
    a, off = source("A"), source("OFF", enabled=False)
    feeds = {a["url"]: rss(("new", "https://a.test/1", ago(1)))}
    assert collect.collect([a, off], {}, fetcher(feeds), NOW)["failed"] == []


def test_run_leaves_existing_file_untouched_when_all_fail(tmp_path):
    config = tmp_path / "feeds.yaml"
    config.write_text("sources:\n- {name: A, url: 'https://a.test/feed', category: news, lang: en}\n", encoding="utf-8")
    output = tmp_path / "items.json"
    output.write_text('{"items": []}', encoding="utf-8")
    assert collect.run(config, output, fetcher({"https://a.test/feed": OSError("down")}), NOW) == 1
    assert output.read_text(encoding="utf-8") == '{"items": []}'


def test_parse_rejects_truncated_feed():
    data = rss(("a", "https://a.test/1", ago(1)), ("b", "https://a.test/2", ago(1)))
    with pytest.raises(ValueError):
        collect.parse_feed(data[: data.rindex(b"<link>")], source(), NOW)


def test_parse_deduplicates_before_applying_limit():
    entries = [("same", "https://a.test/same", NOW - timedelta(hours=i)) for i in range(30)]
    entries.append(("other", "https://a.test/other", ago(2)))
    assert [item["title"] for item in collect.parse_feed(rss(*entries), source(), NOW)] == ["same", "other"]


def test_parse_resolves_relative_link_against_feed_url():
    data = rss(("a", "posts/one", ago(1)))
    items = collect.parse_feed(data, source(), NOW, "https://a.test/news/feed.xml")
    assert [item["url"] for item in items] == ["https://a.test/news/posts/one"]


def test_read_limited_stops_slow_response_at_deadline():
    ticks = iter(range(0, 1000, 10))

    class Slow:
        def read1(self, size):
            return b"x"

    with pytest.raises(TimeoutError):
        collect.read_limited(Slow(), deadline=25, clock=lambda: next(ticks))


def test_decompress_handles_gzip_and_plain_bodies():
    assert collect.decompress(gzip.compress(b"<rss/>")) == b"<rss/>"
    assert collect.decompress(b"<rss/>") == b"<rss/>"


def test_decompress_rejects_oversized_body():
    with pytest.raises(ValueError):
        collect.decompress(gzip.compress(bytes(collect.MAX_BYTES + 10)))
