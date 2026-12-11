"""공식 유튜브 채널의 새 영상 목록(제목, 영상 번호)을 videos/latest.json에 저장한다.

한 채널이 실패하면 지난 목록을 그대로 두고, 항상 성공으로 끝난다.
GEMINI_API_KEY가 있으면 새 제목을 한국어로 번역한다.
"""

import json
import os
import re
import sys
from datetime import datetime

import feedparser

from build import load_yaml
from collect import ROOT, clean_title, fetch
from translate import gemini

PER_CHANNEL = 4
FEED = "https://www.youtube.com/feeds/videos.xml?channel_id="


def is_time(value):
    """build가 읽을 수 있는 시간대 포함 날짜만 저장한다."""
    try:
        return datetime.fromisoformat(value).tzinfo is not None
    except ValueError:
        return False


def parse(data, channel):
    videos = []
    for entry in feedparser.parse(data).entries:
        video = str(entry.get("yt_videoid", ""))
        title = clean_title(entry.get("title", ""))
        published = str(entry.get("published", ""))
        if re.fullmatch(r"[A-Za-z0-9_-]{11}", video) and title and is_time(published):
            videos.append({"id": video, "title": title, "channel": channel, "published": published, "ko": ""})
    if not videos:
        raise ValueError("영상 목록이 비어 있음")
    return sorted(videos, key=lambda v: v["published"], reverse=True)[:PER_CHANNEL]


def load_videos(root):
    path = root / "videos" / "latest.json"
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    except ValueError as error:
        print(f"[영상 목록 건너뜀] {error}", file=sys.stderr)
        return []


def update(root, fetcher, translator=None):
    old = load_videos(root)
    done = {(v["id"], v["title"]): v["ko"] for v in old if v.get("ko")}
    videos = []
    for channel in load_yaml(root / "videos.yaml")["channels"]:
        try:
            data, _ = fetcher(FEED + channel["id"])
            videos += parse(data, channel["name"])
        except Exception as error:  # 한 채널의 실패가 전체를 멈추지 않는다
            print(f"[영상 실패] {channel['name']}: {error}", file=sys.stderr)
            videos += [v for v in old if v["channel"] == channel["name"]]
    for video in videos:
        video["ko"] = done.get((video["id"], video["title"]), "")
    new = [v for v in videos if not v["ko"]]
    if new and translator:
        try:
            for video, ko in zip(new, translator([v["title"] for v in new])):
                video["ko"] = ko
        except Exception as error:  # 번역이 안 되면 원제만 보여준다
            print(f"[영상 번역 실패] {error}", file=sys.stderr)
    videos.sort(key=lambda v: v["published"], reverse=True)
    if videos and videos != old:
        path = root / "videos" / "latest.json"
        path.parent.mkdir(exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(videos, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        os.replace(temporary, path)
    print(f"영상 {len(videos)}건")


if __name__ == "__main__":
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    update(ROOT, fetch, (lambda titles: gemini(titles, key)) if key else None)
