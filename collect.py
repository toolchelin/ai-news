"""RSS/Atom 피드에서 AI 소식의 제목과 링크만 모아 data/items.json에 저장한다."""

import calendar
import html
import json
import os
import re
import sys
import time
import urllib.request
import zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit
from xml.sax import SAXException

import feedparser
import yaml

ROOT = Path(__file__).parent
WINDOW = timedelta(days=7)
MAX_PER_SOURCE = 30
TIMEOUT_SECONDS = 15
MAX_BYTES = 5_000_000
USER_AGENT = "ai-news-collector/0.1"
AI_KEYWORDS = re.compile(
    r"(?<![A-Za-z])(AI|LLM|GPT|ChatGPT|Claude|Gemini|OpenAI|Anthropic|Copilot|Llama)(?![A-Za-z])"
    r"|인공지능|생성형|머신러닝|딥러닝",
    re.IGNORECASE,
)


class AllSourcesFailed(Exception):
    pass


def normalize_url(url):
    """http/https 주소만 정규화해 돌려주고, 나머지는 None."""
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return None
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
        return None
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if not k.lower().startswith("utm_")]
    return urlunsplit(
        (parts.scheme.lower(), parts.netloc.lower(), parts.path, urlencode(query), parts.fragment)
    )


def clean_title(title):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", title)).split())


def parse_feed(data, source, now, base_url=None):
    parsed = feedparser.parse(data)
    truncated = isinstance(parsed.get("bozo_exception"), SAXException)
    if truncated or (not parsed.entries and (parsed.bozo or not parsed.get("version"))):
        raise ValueError("피드로 읽을 수 없는 응답")

    items = []
    for entry in parsed.entries:
        stamp = entry.get("published_parsed") or entry.get("updated_parsed")
        link = entry.get("link", "")
        url = normalize_url(urljoin(base_url or source["url"], link) if link else "")
        title = clean_title(entry.get("title", ""))
        if not (stamp and url and title):
            continue
        published = datetime.fromtimestamp(calendar.timegm(stamp), timezone.utc)
        if not now - WINDOW <= published <= now + timedelta(days=1):
            continue
        if source.get("ai_only") and not AI_KEYWORDS.search(title):
            continue
        items.append(
            {
                "title": title,
                "url": url,
                "source": source["name"],
                "category": source["category"],
                "lang": source["lang"],
                "published": published.isoformat(),
                "excerpt": clean_title(entry.get("summary", ""))[:600],  # 요약용. 보관·공개하지 않는다
            }
        )
    items.sort(key=lambda item: item["published"], reverse=True)
    unique = {}
    for item in items:
        unique.setdefault(item["url"], item)
    return list(unique.values())[:MAX_PER_SOURCE]


def read_limited(response, deadline, clock=time.monotonic):
    """출처당 총 시간과 크기를 제한해 본문을 읽는다."""
    chunks, size = [], 0
    while chunk := response.read1(65536):
        if clock() > deadline:
            raise TimeoutError("응답이 너무 느림")
        size += len(chunk)
        if size > MAX_BYTES:
            raise ValueError("피드가 너무 큼")
        chunks.append(chunk)
    return b"".join(chunks)


def decompress(data):
    """서버가 gzip으로 보낸 본문을 크기 제한 안에서 푼다."""
    if not data.startswith(b"\x1f\x8b"):
        return data
    plain = zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(data, MAX_BYTES + 1)
    if len(plain) > MAX_BYTES:
        raise ValueError("피드가 너무 큼")
    return plain


def fetch(url):
    """(본문, 리디렉션 후 주소)를 돌려준다."""
    deadline = time.monotonic() + TIMEOUT_SECONDS
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        return decompress(read_limited(response, deadline)), response.geturl()


def collect(sources, previous, fetch, now):
    items, failed = [], []
    active = [source for source in sources if source.get("enabled", True)]
    for source in active:
        try:
            data, final_url = fetch(source["url"])
            items += parse_feed(data, source, now, final_url)
        except Exception as error:  # 한 출처의 어떤 실패도 전체를 멈추지 않는다
            print(f"[실패] {source['name']}: {error}", file=sys.stderr)
            failed.append(source["name"])
            items += [
                item
                for item in previous.get("items", [])
                if item["source"] == source["name"] and datetime.fromisoformat(item["published"]) >= now - WINDOW
            ]
    if len(failed) == len(active):
        raise AllSourcesFailed("성공한 출처가 없음")

    unique = {}
    for item in sorted(items, key=lambda item: item["published"], reverse=True):
        unique.setdefault((item["source"], item["url"]), item)
    return {"collected_at": now.isoformat(), "failed": failed, "items": list(unique.values())}


def run(config_path, output_path, fetch, now):
    sources = yaml.safe_load(config_path.read_text(encoding="utf-8"))["sources"]
    previous = json.loads(output_path.read_text(encoding="utf-8")) if output_path.exists() else {}
    try:
        result = collect(sources, previous, fetch, now)
    except AllSourcesFailed as error:
        print(error, file=sys.stderr)
        return 1
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_path.with_suffix(".tmp")
    temporary.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temporary, output_path)
    print(f"{len(result['items'])}건 저장, 실패 {len(result['failed'])}곳")
    return 0


if __name__ == "__main__":
    sys.exit(run(ROOT / "feeds.yaml", ROOT / "data" / "items.json", fetch, datetime.now(timezone.utc)))
