"""공식 유튜브 채널의 영상 목록(제목, 영상 번호)을 videos/latest.json에 쌓는다.

피드는 채널마다 최근 15개만 주므로, 한 번 담은 영상은 지우지 않고 모은다.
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
from translate import BATCH, MAX_BATCHES, gemini

FEED = "https://www.youtube.com/feeds/videos.xml?channel_id="


def is_time(value):
    """build가 읽을 수 있는 시간대 포함 날짜만 저장한다."""
    try:
        return datetime.fromisoformat(value).tzinfo is not None
    except ValueError:
        return False


MUSK = re.compile(r"\b(elon|musk|grok|xai|tesla|spacex)\b", re.IGNORECASE)  # 제목에서만 본다


def find_speaker(title, summary, people):
    """제목에서 먼저, 없으면 설명 앞부분에서 이름을 찾는다."""
    for text in (title, summary[:400]):
        for person in people:
            if re.search(rf"\b{re.escape(person['name'])}\b", text, re.IGNORECASE):
                return person["ko"]
    return ""


def parse(data, channel, people=()):
    videos = []
    for entry in feedparser.parse(data).entries:
        video = str(entry.get("yt_videoid", ""))
        title = clean_title(entry.get("title", ""))
        published = str(entry.get("published", ""))
        if re.fullmatch(r"[A-Za-z0-9_-]{11}", video) and title and is_time(published):
            speaker = find_speaker(title, str(entry.get("summary", "")), people)
            videos.append({"id": video, "title": title, "channel": channel, "published": published, "ko": "", "speaker": speaker, "musk": bool(MUSK.search(title))})
    if not videos:
        raise ValueError("영상 목록이 비어 있음")
    return videos


def load_videos(root):
    path = root / "videos" / "latest.json"
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    except ValueError as error:
        print(f"[영상 목록 건너뜀] {error}", file=sys.stderr)
        return []


def save(root, videos, old):
    if videos == old:
        return
    path = root / "videos" / "latest.json"
    path.parent.mkdir(exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(videos, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def update(root, fetcher, translator=None):
    config = load_yaml(root / "videos.yaml")
    since = str(config.get("since") or "")
    names = [channel["name"] for channel in config["channels"]]
    old = load_videos(root)
    done = {(v["id"], v["title"]): v["ko"] for v in old if v.get("ko")}
    # 목록에서 뺀 채널의 영상은 함께 지운다
    found = {v["id"]: v for v in old if v["channel"] in names}
    for channel in config["channels"]:
        try:
            data, _ = fetcher(FEED + channel["id"])
            for video in parse(data, channel["name"], config.get("people") or []):
                # 인터뷰 채널은 임원이 나온 영상만, 같은 장면을 자른 짧은 영상은 뺀다
                if channel.get("only") and not re.search(channel["only"], video["title"], re.IGNORECASE):
                    continue
                video["musk"] = video["musk"] or bool(channel.get("musk"))
                wanted = video["speaker"] or video["musk"]
                if (channel.get("talks_only") and not wanted) or ((channel.get("talks_only") or channel.get("musk")) and "#shorts" in video["title"].lower()):
                    continue
                found[video["id"]] = video
        except Exception as error:  # 한 채널의 실패가 전체를 멈추지 않는다. 지난 영상은 남는다
            print(f"[영상 실패] {channel['name']}: {error}", file=sys.stderr)
    videos = sorted(
        (dict(v) for v in found.values() if v["published"] >= since),
        key=lambda v: (v["published"], v["id"]),
        reverse=True,
    )
    for video in videos:
        video["ko"] = done.get((video["id"], video["title"]), "")
    save(root, videos, old)  # 번역이 시간 제한에 걸려도 새 영상은 남도록 먼저 저장한다
    new = [v for v in videos if not v["ko"]]
    for start in range(0, min(len(new), BATCH * MAX_BATCHES) if translator else 0, BATCH):
        batch = new[start : start + BATCH]
        try:
            for video, ko in zip(batch, translator([v["title"] for v in batch])):
                video["ko"] = ko
        except Exception as error:  # 번역이 안 되면 원제만 보여주고 다음 실행에서 다시 한다
            print(f"[영상 번역 실패] {error}", file=sys.stderr)
    save(root, videos, old)
    print(f"영상 {len(videos)}건")


if __name__ == "__main__":
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    update(ROOT, fetch, (lambda titles: gemini(titles, key)) if key else None)
