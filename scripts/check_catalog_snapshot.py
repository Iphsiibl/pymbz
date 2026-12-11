"""对照脚本：接口返回的课程名 / 门数 / 课时 / 时长 vs 上游快照原文。

用法（项目根目录，需本地后端在 8000 端口运行）：
    python -m scripts.check_catalog_snapshot

上游四页快照共 38 条记录，**按课程 id 去重后 32 门**（JavaSE 六部分在第 1/2/3 页重复出现）。
本脚本合并四页 → 去重 → 与接口返回逐门对照。

只读，不改库。输出逐门对照表 + 一致性结论。
"""

from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

DATA_DIR = Path(__file__).parent / "data"
SNAPSHOT_PATHS = tuple(DATA_DIR / f"upstream_courses_page{page}.json" for page in (1, 2, 3, 4))
API_URL = "http://127.0.0.1:8000/api/v1/catalog/courses?page=1&pageSize=24"
API_URL_PAGE2 = "http://127.0.0.1:8000/api/v1/catalog/courses?page=2&pageSize=24"


def load_snapshot_items() -> tuple[list[dict], int, int]:
    """合并四页快照并按课程 id 去重。

    返回 (去重后的条目列表, 四页原始条数, 重复条数)。
    """
    merged: list[dict] = []
    seen: set[str] = set()
    raw_count = 0
    for path in SNAPSHOT_PATHS:
        raw = json.loads(path.read_text(encoding="utf-8"))
        for item in raw["data"]["items"]:
            raw_count += 1
            course_id = str(item["id"])
            if course_id in seen:
                continue
            seen.add(course_id)
            merged.append(item)
    return merged, raw_count, raw_count - len(merged)


def fetch_api_items() -> tuple[list[dict], int]:
    """拉接口的全部分页（每页 24 条），返回 (条目列表, total)。"""
    items: list[dict] = []
    total = 0
    for url in (API_URL, API_URL_PAGE2):
        with urllib.request.urlopen(url, timeout=15) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        data = payload["data"]
        total = data["total"]
        items.extend(data["items"])
    return items, total


def main() -> int:
    snapshot_items, raw_count, duplicated = load_snapshot_items()
    api_items, api_total = fetch_api_items()

    print(
        f"上游四页原始条数：{raw_count} ｜ 按课程 id 去重后：{len(snapshot_items)} 门"
        f" ｜ 重复条数：{duplicated}"
    )
    print(f"接口返回门数：{len(api_items)} ｜ total={api_total}")
    print()
    print("| # | 快照课程名 | 页面（接口）课程名 | 名称一致 | 课时 | 时长 |")
    print("|---|---|---|---|---|---|")

    by_id = {item["courseId"]: item for item in api_items}
    ok = len(snapshot_items) == len(api_items) == api_total
    for index, source in enumerate(snapshot_items, start=1):
        course_id = str(source["id"])
        api_item = by_id.get(course_id)
        name_ok = api_item is not None and api_item["title"] == source["title"]
        ok = ok and name_ok
        lesson_ok = api_item is not None and api_item["lessonNum"] == source["lessonNum"]
        duration_ok = api_item is not None and api_item["durationSeconds"] == (
            int(source["duration"]) if source["duration"] is not None else None
        )
        ok = ok and lesson_ok and duration_ok
        source_duration = int(source["duration"]) if source["duration"] is not None else "上游未提供"
        api_duration = (
            api_item["durationSeconds"] if api_item and api_item["durationSeconds"] is not None else "-"
        )
        print(
            f"| {index} | {source['title']} | {api_item['title'] if api_item else '（缺失）'} "
            f"| {'✅' if name_ok else '❌'} | "
            f"{source['lessonNum']} / {api_item['lessonNum'] if api_item else '-'} "
            f"{'✅' if lesson_ok else '❌'} | "
            f"{source_duration} / {api_duration} "
            f"{'✅' if duration_ok else '❌'} |"
        )

    print()
    print("结论：" + ("✅ 门数、课程名、课时数、时长与快照逐项一致" if ok else "❌ 存在不一致"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
