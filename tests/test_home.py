import build


def day(short, digest, items):
    return {"short": short, "digest": digest, "items": items}


def digest_row(n):
    return {"ko_title": f"요약{n}", "url": f"https://e.com/{n}", "source": "S", "summary": "s", "use": "u", "original": "o"}


def item(n):
    return {"ko": "", "title": f"title{n}", "url": f"https://e.com/i{n}", "source": "S"}


def test_pickups_take_newest_digests_up_to_limit_across_days():
    days = [day("12/15", [digest_row(1), digest_row(2)], []), day("12/14", [digest_row(3), digest_row(4), digest_row(5), digest_row(6)], [])]
    out = build.home_extras(days, [], [])
    assert [row["ko_title"] for row in out["pickups"]] == ["요약1", "요약2", "요약3", "요약4", "요약5"]


def test_latest_columns_use_korean_title_and_cap_counts():
    days = [day("12/15", [], [{**item(i), "ko": f"한글{i}" if i == 0 else ""} for i in range(7)])]
    picks = [{"title": f"툴{i}", "url": f"https://t/{i}", "day_label": "12월 1일"} for i in range(5)]
    groups = [{"rows": [{"title": f"p{i}", "ko": "", "url": f"https://r/{i}", "short": "12/1", "published": f"2026-12-0{i + 1}T00:00:00+00:00"} for i in range(5)]}]
    out = build.home_extras(days, picks, groups)
    assert len(out["latest_news"]) == 5 and out["latest_news"][0]["title"] == "한글0"
    assert len(out["latest_tools"]) == 3
    assert [row["title"] for row in out["latest_research"]] == ["p4", "p3", "p2"]


def test_empty_inputs_give_empty_sections():
    out = build.home_extras([], [], [])
    assert out == {"pickups": [], "latest_news": [], "latest_tools": [], "latest_research": []}
