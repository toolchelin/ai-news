"""data/items.json과 picks/*.yaml로 dist/index.html을 만든다.

초안(draft: true)까지 보려면: python build.py --drafts
"""

import json
import re
import shutil
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

import yaml
from jinja2 import Environment, FileSystemLoader

from classify import COMPANIES, FIELDS, classify
from collect import ROOT, WINDOW, normalize_url

KST = timezone(timedelta(hours=9))
PRICES = ("무료", "일부 유료", "유료", "해당 없음")
IMAGE_TYPES = (".png", ".jpg", ".jpeg", ".webp")
PICK_FIELDS = ("title", "summary", "url", "source", "date", "price")


def load_yaml(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def day_label(day):
    return f"{day.month}월 {day.day}일"


def check_evidence(path, pick):
    """직접 써본 화면 캡처 목록. picks/img 안의 그림 파일과 설명이 모두 있어야 한다."""
    evidence = pick.get("evidence") or []
    if not isinstance(evidence, list):
        raise ValueError(f"{path.name}: evidence는 목록이어야 함")
    if evidence and not pick.get("tried"):
        raise ValueError(f"{path.name}: evidence는 직접 써본 글(tried: true)에만")
    for entry in evidence:
        name = str(entry.get("image") or "") if isinstance(entry, dict) else ""
        if Path(name).name != name or Path(name).suffix.lower() not in IMAGE_TYPES:
            raise ValueError(f"{path.name}: image는 {IMAGE_TYPES} 파일 이름만")
        image = path.parent / "img" / name
        if image.is_symlink() or not image.is_file():  # 링크로 바깥 파일이 공개되지 않게
            raise ValueError(f"{path.name}: picks/img/{name} 파일이 없음")
        if not str(entry.get("caption") or "").strip():
            raise ValueError(f"{path.name}: {name}의 caption이 비어 있음")
    return evidence


def board_settings(site):
    """게시판 주소와 공개용 키. 비어 있으면 게시판을 만들지 않는다."""
    board = site.get("board") or {}
    url, key = str(board.get("url") or "").strip().rstrip("/"), str(board.get("key") or "").strip()
    if not url and not key:
        return None
    if not re.fullmatch(r"https://[a-z0-9]+\.supabase\.co", url):
        raise ValueError("board.url은 https://프로젝트.supabase.co 형식")
    # 비밀 키가 공개 페이지에 실리면 누구나 모든 글을 지울 수 있다
    if not re.fullmatch(r"sb_publishable_[A-Za-z0-9_-]+", key):
        raise ValueError("board.key는 sb_publishable_ 로 시작하는 공개용 키만")
    return {"url": url, "key": key}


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
        insta = str(pick.get("insta") or "")
        if insta and not re.fullmatch(r"https://www\.instagram\.com/(p|reel)/[A-Za-z0-9_-]+/", insta):
            raise ValueError(f"{path.name}: insta는 https://www.instagram.com/p/... 게시물 주소만")
        picks.append({**pick, "evidence": check_evidence(path, pick), "url": url, "day": day, "day_label": day_label(day)})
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


def featured_research(root, groups):
    """research.yaml 의 featured(릴스에 소개한 글)를 적은 순서대로. reel_titles 가 있으면 릴스에서 쓴 제목을 붙인다."""
    config = load_yaml(root / "research.yaml")
    rows = {row["url"]: row for group in groups for row in group["rows"]}
    titles = config.get("reel_titles")
    titles = titles if isinstance(titles, dict) else {}
    return [{**rows[url], "reel_title": titles.get(url, "")} for url in config.get("featured") or [] if url in rows]


OWN_HOSTS = {"youtube": ("youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"), "shorts": ("youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"),
             "reel": ("instagram.com", "www.instagram.com")}
OWN_LABELS = {"youtube": "유튜브에서 보기", "shorts": "쇼츠로 보기", "reel": "인스타 릴스로 보기"}


def own_videos(root, limit=6):
    """mine.yaml 의 직접 올린 영상. 허용한 사이트의 https 주소만 담는다."""
    path = root / "mine.yaml"
    if not path.exists():
        return []
    rows = []
    for entry in (load_yaml(path) or {}).get("items") or []:
        title = str(entry.get("title") or "").strip()
        links = []
        for key in ("youtube", "shorts", "reel"):
            url = str(entry.get(key) or "").strip()
            if url:
                parts = urlsplit(url)
                if parts.scheme != "https" or (parts.hostname or "").lower() not in OWN_HOSTS[key]:
                    raise ValueError(f"mine.yaml: {key} 주소가 올바르지 않음: {url}")
                links.append({"url": url, "label": OWN_LABELS[key]})
        if title and links:
            rows.append({"title": title, "note": str(entry.get("note") or "").strip(), "links": links})
    return rows[:limit]


def home_extras(days, picks, research, limit=5):
    """첫 화면용: 오늘의 Pick(요약이 있는 최신 소식 최대 5건)과 최신 열(뉴스·툴·연구)."""
    pickups = [row for day in days for row in day["digest"]][:limit]
    news = [
        {"title": item["ko"] or item["title"], "url": item["url"], "source": item["source"], "short": day["short"]}
        for day in days
        for item in day["items"]
    ][:limit]
    tools = [{"title": pick["title"], "url": pick["url"], "day_label": pick["day_label"]} for pick in picks[:3]]
    rows = sorted((row for group in research for row in group["rows"]), key=lambda row: row["published"], reverse=True)
    papers = [{"title": row.get("ko") or row["title"], "url": row["url"], "short": row["short"]} for row in rows[:3]]
    return {"pickups": pickups, "latest_news": news, "latest_tools": tools, "latest_research": papers}


def instagram_id(site):
    """주소에 그대로 들어가므로 인스타 아이디에 쓰는 글자만 받는다."""
    name = str(site.get("instagram") or "")
    return name if re.fullmatch(r"[A-Za-z0-9._]{1,30}", name) and name.strip(".") else ""


def research_groups(root, hidden=()):
    """분야(research.yaml 순서)별 연구 글. 글이 없는 분야는 뺀다."""
    from research import load_research

    rows = load_research(root)
    if not rows:
        return []
    blocked = {normalize_url(url) for url in hidden}
    groups = []
    for group in load_yaml(root / "research.yaml")["groups"]:
        mine = []
        for row in rows:
            if row["group"] != group["id"] or normalize_url(row["url"]) != row["url"] or row["url"] in blocked:
                continue
            day = datetime.fromisoformat(row["published"]).astimezone(KST)
            found = classify(row["title"], row.get("ko"))
            found["search"] = f"{found['search']} {row.get('note', '')}"
            mine.append({**row, "short": f"{day.month}/{day.day}", "companies": found["companies"], "search": f"{found['search']} {group['name']}".lower()})
        if mine:
            groups.append({"id": group["id"], "name": group["name"], "rows": mine})
    return groups


def video_periods(videos, now):
    """이번 달 영상은 주(월~일)로, 지난 영상은 달로 묶는다. 묶음 안은 분야별."""
    today = now.astimezone(KST).date()
    monday = today - timedelta(days=today.weekday())
    periods = {}
    talks = [video for video in videos if video.get("speaker")]  # 임원 영상은 기간과 상관없이 한곳에
    if talks:
        periods["d-talks"] = {"id": "d-talks", "label": "🎤 CEO·임원", "title": "CEO·임원 이야기", "videos": list(talks)}
    from videos import MUSK
    videos = [{**v, "musk": bool(v.get("musk") or MUSK.search(v.get("title", "")))} for v in videos]  # 예전에 저장한 영상도 제목으로 확인
    musk = [video for video in videos if video.get("musk") and not video.get("speaker")]
    if musk:
        periods["d-musk"] = {"id": "d-musk", "label": "🚀 일론 머스크", "title": "일론 머스크 관련", "videos": list(musk)}
    for video in videos:  # 이미 최신 순
        if video.get("speaker") or video.get("musk"):
            continue
        day = local_time(video).date()
        if (day.year, day.month) >= (today.year, today.month):
            start = day - timedelta(days=day.weekday())
            first = max(start, today.replace(day=1))
            last = start + timedelta(days=6)
            span = f"{first.month}/{first.day}~{last.month}/{last.day}"
            weeks_ago = (monday - start).days // 7
            label = {0: "이번 주", 1: "지난 주"}.get(weeks_ago, span)
            key, title = f"d-w{start.isoformat()}", f"{label} ({span})" if label != span else span
        else:
            label = f"{day.month}월" if day.year == today.year else f"{day.year}년 {day.month}월"
            key, title = f"d-m{day.year}-{day.month:02d}", label
        periods.setdefault(key, {"id": key, "label": label, "title": title, "videos": []})["videos"].append(video)
    for period in periods.values():
        rows = period.pop("videos")
        period["count"] = len(rows)
        if period["id"] in ("d-talks", "d-musk"):  # 인물 탭은 분야로 나누지 않고 최신 순
            period["groups"] = [("최신 순", rows)]
            continue
        period["groups"] = [(field, found) for field in FIELDS if (found := [v for v in rows if v["field"] == field])]
    return list(periods.values())


def counter_code(site):
    """주소와 보안 정책에 그대로 들어가므로 영문 소문자·숫자·하이픈만 받는다."""
    code = str(site.get("goatcounter") or "")
    return code if re.fullmatch(r"[a-z0-9-]+", code) else ""


def build(root, output, drafts=False, now=None):
    from archive import load  # archive가 이 모듈을 가져오므로 여기서 가져온다
    from digest import load_digests
    from videos import load_videos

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
    items = [{**item, **classify(item["title"], item["ko"], item["source"])} for item in items]
    picks = load_picks(root / "picks", drafts)
    digests = load_digests(root)
    videos = [
        {
            **video,
            **classify(video["title"], video.get("ko"), video["channel"], video.get("speaker")),
            "day": day_label(datetime.fromisoformat(video["published"]).astimezone(KST)),
        }
        for video in load_videos(root)
        # 삭제 요청받은 영상은 site.yaml의 hidden에 시청 주소를 적는다
        if f"https://www.youtube.com/watch?v={video['id']}" not in (site.get("hidden") or [])
    ]
    research = research_groups(root, site.get("hidden") or [])
    months = sorted(
        {local_time(item).strftime("%Y-%m") for item in items} | {pick["day"].strftime("%Y-%m") for pick in picks},
        reverse=True,
    )
    labels = {month: f"{int(month[:4])}년 {int(month[5:])}월" for month in months}

    environment = Environment(loader=FileSystemLoader(ROOT / "templates"), autoescape=True)
    template = environment.get_template("index.html")
    shared = {
        "site": site,
        "counter": counter_code(site),
        "instagram": instagram_id(site),
        "board": board_settings(site),
        "months": list(labels.items()),
        "collected": f"{day_label(collected)} {collected:%H:%M}",
        "drafts": drafts,
        "videos": videos,
        "research": research,
        "periods": video_periods(videos, now),
        "fields": FIELDS,
        "companies": COMPANIES,
        "today": f"{day_label(collected)} {'월화수목금토일'[collected.weekday()]}요일",
    }
    output.mkdir(parents=True, exist_ok=True)
    for name in ("icon.svg", "og.png"):
        shutil.copyfile(ROOT / "static" / name, output / name)
    # 글에 실제로 쓴 캡처만 공개 폴더로 옮긴다
    shutil.rmtree(output / "evidence", ignore_errors=True)
    for name in {entry["image"] for pick in picks for entry in pick["evidence"]}:
        (output / "evidence").mkdir(exist_ok=True)
        shutil.copyfile(root / "picks" / "img" / name, output / "evidence" / name)
    for month in months:
        page = template.render(
            **shared,
            month=month,
            month_label=labels[month],
            picks=picks,
            days=by_day([item for item in items if local_time(item).strftime("%Y-%m") == month], digests),
        )
        (output / f"{month}.html").write_text(page, encoding="utf-8")

    recent = [item for item in items if local_time(item) >= now - WINDOW]
    if shared["board"]:
        (output / "board.html").write_text(environment.get_template("board.html").render(**shared, picks=picks), encoding="utf-8")
    else:
        (output / "board.html").unlink(missing_ok=True)
    if videos:
        page = environment.get_template("videos.html").render(**shared, picks=picks)
        (output / "videos.html").write_text(page, encoding="utf-8")
    else:
        (output / "videos.html").unlink(missing_ok=True)
    if picks:
        (output / "picks.html").write_text(environment.get_template("picks.html").render(**shared, picks=picks), encoding="utf-8")
    else:
        (output / "picks.html").unlink(missing_ok=True)
    if research:
        names = [group["name"] for group in research]
        page = environment.get_template("research.html").render(**{**shared, "fields": names}, picks=picks, groups=research, featured=featured_research(root, research))
        (output / "research.html").write_text(page, encoding="utf-8")
    else:
        (output / "research.html").unlink(missing_ok=True)
    target = output / "index.html"
    # 프로필 링크로 들어오면 늘 첫 화면이므로, 릴스에서 본 이야기를 여기에 둔다
    reels = featured_research(root, research)[:3] if research else []
    days = by_day(recent, digests)
    target.write_text(
        template.render(**shared, month=None, picks=picks, days=days, reels=reels, mine=own_videos(root), **home_extras(days, picks, research)),
        encoding="utf-8",
    )
    return target


if __name__ == "__main__":
    drafts = "--drafts" in sys.argv
    # 초안 미리보기는 공개 폴더(dist)와 섞이지 않게 따로 만든다
    print(build(ROOT, ROOT / ("preview" if drafts else "dist"), drafts))
