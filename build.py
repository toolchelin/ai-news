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
FRONT_PICKS = 5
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


def publishable(items, sources, hidden=()):
    """공개 가능한 출처의 http/https 항목만, 주소를 정규화해 돌려준다."""
    allowed = {source["name"] for source in sources if source.get("publish") is True}
    blocked = {normalize_url(url) for url in hidden}
    result = []
    for item in items:
        url = normalize_url(item["url"])
        if item["source"] in allowed and url and url not in blocked:
            result.append({**item, "url": url})
    return result


def local_time(item):
    return datetime.fromisoformat(item["published"]).astimezone(KST)


def by_day(items, digests=None):
    """최신 날짜부터 (id, 버튼 글자, 요일, 제목, 항목들)로 묶는다."""
    days = {}
    for item in sorted(items, key=lambda item: item["published"], reverse=True):
        days.setdefault(local_time(item).date(), []).append(item)
    return [
        {
            "id": f"d-{day.isoformat()}",
            "short": f"{day.month}/{day.day}",
            "weekday": "월화수목금토일"[day.weekday()],
            "label": day_label(day),
            # 지금도 공개할 수 있는 기사의 요약만 싣는다
            "digest": [row for row in (digests or {}).get(day.isoformat(), []) if (row["url"], row["original"]) in {(item["url"], item["title"]) for item in entries}],
            "items": [{**item, "time": f"{local_time(item):%H:%M}"} for item in entries],
        }
        for day, entries in days.items()
    ]


def build(root, output, drafts=False, now=None):
    from archive import load  # archive가 이 모듈을 가져오므로 여기서 가져온다
    from digest import load_digests

    now = now or datetime.now(timezone.utc)
    data = json.loads((root / "data" / "items.json").read_text(encoding="utf-8"))
    collected = datetime.fromisoformat(data["collected_at"]).astimezone(KST)
    sources = load_yaml(root / "feeds.yaml")["sources"]
    site = load_yaml(root / "site.yaml")
    # 같은 주소는 뒤에 오는 이번 수집분이 보관분을 덮어쓴다
    items = list({item["url"]: item for item in publishable(load(root) + data["items"], sources, site.get("hidden") or [])}.values())
    translations_path = root / "translations" / "ko.json"
    translations = json.loads(translations_path.read_text(encoding="utf-8")) if translations_path.exists() else {}
    # 원제가 바뀐 항목의 옛 번역은 쓰지 않는다
    items = [
        {**item, "ko": translations[item["url"]]["ko"]}
        if translations.get(item["url"], {}).get("title") == item["title"]
        else {**item, "ko": ""}
        for item in items
    ]
    picks = load_picks(root / "picks", drafts)
    digests = load_digests(root)
    months = sorted(
        {local_time(item).strftime("%Y-%m") for item in items} | {pick["day"].strftime("%Y-%m") for pick in picks},
        reverse=True,
    )
    labels = {month: f"{int(month[:4])}년 {int(month[5:])}월" for month in months}

    environment = Environment(loader=FileSystemLoader(ROOT / "templates"), autoescape=True)
    template = environment.get_template("index.html")
    shared = {
        "site": site,
        "months": list(labels.items()),
        "collected": f"{day_label(collected)} {collected:%H:%M}",
        "drafts": drafts,
        "today": f"{day_label(collected)} {'월화수목금토일'[collected.weekday()]}요일",
    }
    output.mkdir(parents=True, exist_ok=True)
    for month in months:
        page = template.render(
            **shared,
            month=month,
            month_label=labels[month],
            picks=[pick for pick in picks if pick["day"].strftime("%Y-%m") == month],
            days=by_day([item for item in items if local_time(item).strftime("%Y-%m") == month], digests),
        )
        (output / f"{month}.html").write_text(page, encoding="utf-8")

    recent = [item for item in items if local_time(item) >= now - WINDOW]
    target = output / "index.html"
    target.write_text(
        template.render(**shared, month=None, picks=picks[:FRONT_PICKS], days=by_day(recent, digests)), encoding="utf-8"
    )
    return target


if __name__ == "__main__":
    drafts = "--drafts" in sys.argv
    # 초안 미리보기는 공개 폴더(dist)와 섞이지 않게 따로 만든다
    print(build(ROOT, ROOT / ("preview" if drafts else "dist"), drafts))
