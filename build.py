"""data/items.json과 picks/*.yaml로 dist/index.html을 만든다.

초안(draft: true)까지 보려면: python build.py --drafts
"""

import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader

from collect import ROOT, WINDOW, normalize_url

KST = timezone(timedelta(hours=9))
PRICES = ("무료", "일부 유료", "유료", "해당 없음")
PICK_FIELDS = ("title", "summary", "url", "source", "date", "price")


def load_yaml(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def day_label(day):
    return f"{day.month}월 {day.day}일"


def load_picks(folder, drafts):
    picks = []
    for path in sorted(folder.glob("*.yaml")):
        pick = load_yaml(path)
        if not isinstance(pick, dict):
            raise ValueError(f"{path.name}: 형식이 잘못됨")
        for field in ("draft", "tried"):
            if not isinstance(pick.get(field, False), bool):
                raise ValueError(f"{path.name}: {field}는 따옴표 없이 true 또는 false")
        if pick.get("draft") and not drafts:
            continue
        missing = [field for field in PICK_FIELDS if not str(pick.get(field) or "").strip()]
        if missing:
            raise ValueError(f"{path.name}: 빈 항목 {missing}")
        if pick["price"] not in PRICES:
            raise ValueError(f"{path.name}: price는 {PRICES} 중 하나")
        url = normalize_url(str(pick["url"]))
        if not url:
            raise ValueError(f"{path.name}: url은 http/https 주소여야 함")
        day = date.fromisoformat(str(pick["date"]))
        picks.append({**pick, "url": url, "day": day, "day_label": day_label(day)})
    return sorted(picks, key=lambda pick: pick["day"], reverse=True)


def public_items(items, sources, now):
    """공개 가능한 출처만 남긴 뒤 URL 중복을 제거하고 날짜별로 묶는다."""
    allowed = {source["name"] for source in sources if source.get("publish") is True}
    unique = {}
    for item in sorted(items, key=lambda item: item["published"], reverse=True):
        url = normalize_url(item["url"])
        recent = datetime.fromisoformat(item["published"]) >= now - WINDOW
        if item["source"] in allowed and url and recent:
            unique.setdefault(url, {**item, "url": url})

    days = {}
    for item in unique.values():
        local = datetime.fromisoformat(item["published"]).astimezone(KST)
        days.setdefault(day_label(local), []).append(item)
    return list(days.items())


def build(root, output, drafts=False, now=None):
    now = now or datetime.now(timezone.utc)
    data = json.loads((root / "data" / "items.json").read_text(encoding="utf-8"))
    collected = datetime.fromisoformat(data["collected_at"]).astimezone(KST)
    environment = Environment(loader=FileSystemLoader(ROOT / "templates"), autoescape=True)
    page = environment.get_template("index.html").render(
        site=load_yaml(root / "site.yaml"),
        picks=load_picks(root / "picks", drafts),
        days=public_items(data["items"], load_yaml(root / "feeds.yaml")["sources"], now),
        collected=f"{day_label(collected)} {collected:%H:%M}",
        drafts=drafts,
    )
    output.mkdir(parents=True, exist_ok=True)
    target = output / "index.html"
    target.write_text(page, encoding="utf-8")
    return target


if __name__ == "__main__":
    drafts = "--drafts" in sys.argv
    # 초안 미리보기는 공개 폴더(dist)와 섞이지 않게 따로 만든다
    print(build(ROOT, ROOT / ("preview" if drafts else "dist"), drafts))
