"""AI 논문(arXiv)과 대학 연구 소식의 제목·링크를 분야별로 research/latest.json에 쌓는다.

한 곳이 실패하면 지난 목록을 그대로 두고, 항상 성공으로 끝난다.
GEMINI_API_KEY가 있으면 새 제목을 한국어로 번역한다.
"""

import calendar
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone

import feedparser

from build import load_yaml
from collect import ROOT, clean_title, fetch, normalize_url
from translate import BATCH, MAX_BATCHES, gemini

API = "https://export.arxiv.org/api/query?search_query=cat:{}&sortBy=submittedDate&sortOrder=descending&max_results={}"
PAUSE = 3  # arXiv API는 3초에 한 번까지


def parse(data, group):
    rows = []
    for entry in feedparser.parse(data).entries:
        stamp = entry.get("published_parsed") or entry.get("updated_parsed")
        url = normalize_url(str(entry.get("link", "")))
        if url and "arxiv.org/abs/" in url:
            url = re.sub(r"v\d+$", "", url)  # 개정판이 올라와도 같은 논문 하나로 센다
        title = clean_title(entry.get("title", ""))
        if stamp and url and title:
            published = datetime.fromtimestamp(calendar.timegm(stamp), timezone.utc).isoformat()
            rows.append({"url": url, "title": title, "group": group["id"], "source": group.get("source", "arXiv"), "published": published, "ko": ""})
    if not rows:
        raise ValueError("목록이 비어 있음")
    return rows


def load_research(root):
    path = root / "research" / "latest.json"
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    except ValueError as error:
        print(f"[연구 목록 건너뜀] {error}", file=sys.stderr)
        return []


def save(root, rows, old):
    if rows == old:
        return
    path = root / "research" / "latest.json"
    path.parent.mkdir(exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def update(root, fetcher, translator=None, now=None, pause=time.sleep):
    config = load_yaml(root / "research.yaml")
    since = ((now or datetime.now(timezone.utc)) - timedelta(days=config["days"])).isoformat()
    old = load_research(root)
    done = {(row["url"], row["title"]): row["ko"] for row in old if row.get("ko")}
    found = {row["url"]: row for row in old}
    for group in config["groups"]:
        try:
            if group.get("arxiv"):
                url = API.format(group["arxiv"], config["per_group"])
            else:
                url = group["feed"]
            try:
                data, _ = fetcher(url)
            except TimeoutError:  # arXiv는 가끔 느려서 한 번 더 부른다
                pause(PAUSE)
                data, _ = fetcher(url)
            for row in parse(data, group):
                # 여러 분야에 걸친 논문은 먼저 담긴 분야에 둔다
                found[row["url"]] = {**row, "group": found.get(row["url"], row)["group"]}
        except Exception as error:  # 한 곳의 실패가 전체를 멈추지 않는다. 지난 목록은 남는다
            print(f"[연구 실패] {group['name']}: {error}", file=sys.stderr)
        if group.get("arxiv"):
            pause(PAUSE)
    rows = []
    for group in config["groups"]:
        mine = [dict(r) for r in found.values() if r["group"] == group["id"] and r["published"] >= since]
        rows += sorted(mine, key=lambda r: (r["published"], r["url"]), reverse=True)[: config["per_group"]]
    for row in rows:
        row["ko"] = done.get((row["url"], row["title"]), "")
    save(root, rows, old)  # 번역이 시간 제한에 걸려도 새 글은 남도록 먼저 저장한다
    new = [row for row in rows if not row["ko"]]
    for start in range(0, min(len(new), BATCH * MAX_BATCHES) if translator else 0, BATCH):
        batch = new[start : start + BATCH]
        try:
            for row, ko in zip(batch, translator([r["title"] for r in batch])):
                row["ko"] = ko
        except ValueError as error:  # 이 묶음의 응답만 이상하면 다음 묶음은 계속한다
            print(f"[연구 번역 건너뜀] {error}", file=sys.stderr)
        except Exception as error:  # 한도 초과 등은 더 부르지 않고, 다음 실행에서 다시 한다
            print(f"[연구 번역 실패] {error}", file=sys.stderr)
            break
    save(root, rows, old)
    print(f"연구 {len(rows)}건")


if __name__ == "__main__":
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    update(ROOT, fetch, (lambda titles: gemini(titles, key)) if key else None)
