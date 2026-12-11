"""공개 가능한 소식의 제목과 링크를 archive/YYYY-MM.json에 계속 쌓는다."""

import json
import os
from datetime import datetime

from build import KST, load_yaml, publishable
from collect import ROOT

FIELDS = ("title", "url", "source", "published", "lang")


def month_of(item):
    return datetime.fromisoformat(item["published"]).astimezone(KST).strftime("%Y-%m")


def load(root):
    items = []
    for path in sorted((root / "archive").glob("*.json")):
        items += json.loads(path.read_text(encoding="utf-8"))
    return items


def update(root):
    """새 항목을 합치고, 이미 저장한 항목에도 현재 공개 조건과 숨김 목록을 적용한다."""
    data = json.loads((root / "data" / "items.json").read_text(encoding="utf-8"))
    sources = load_yaml(root / "feeds.yaml")["sources"]
    hidden = load_yaml(root / "site.yaml").get("hidden") or []
    months = {}
    for item in publishable(data["items"], sources, hidden):
        months.setdefault(month_of(item), []).append({field: item.get(field, "") for field in FIELDS})

    folder = root / "archive"
    folder.mkdir(exist_ok=True)
    for month in set(months) | {path.stem for path in folder.glob("*.json")}:
        path = folder / f"{month}.json"
        old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
        merged = {item["url"]: item for item in publishable(old, sources, hidden) + months.get(month, [])}
        result = sorted(merged.values(), key=lambda item: (item["published"], item["url"]), reverse=True)
        if not result:
            path.unlink(missing_ok=True)
        elif result != old:
            temporary = path.with_suffix(".tmp")
            temporary.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            os.replace(temporary, path)


if __name__ == "__main__":
    update(ROOT)
