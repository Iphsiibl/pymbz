"""把数据库里的课件文本导出成 data/clean/<doc_id>.md（云端「查看课件原文」用）。

背景
----
智能助教的溯源条目（sources）里带 ``docId`` / ``docTitle``，前端点「查看课件原文」
会请求 ``GET /api/v1/teaching/sources/<doc_id>/markdown``；后端由
``contexts/teaching_assistant/infrastructure/document_store.py`` 解析成
``data/clean/<doc_id>.md``。

而云端（Docker 部署）没有 PDF 原始课件，素材来源是 ``TA_MATERIAL_SOURCE=db``
（``chapter.content_md`` / ``video.content_md``）。向量库已经能从库里取材，
但 ``document_store`` 只认文件系统里的 md —— 于是「查看原文」404。

本脚本把库里的 content_md 落成同样命名的 md 文件，补齐这条链路：

    python -m scripts.export_materials          # 导出到 data/clean/
    python -m scripts.export_materials --dry-run # 只看会写哪些文件

约定
----
- 文件名用 **视频 id / 章节 id**（与 ``TA_MATERIAL_SOURCE=db`` 建库时的 doc_id 一致），
  不是 PDF 文件名；这样 sources 里的 docId 才能直接命中。
- 幂等：重复跑会覆盖同名文件，内容以库里的 content_md 为准。
- 只导出 ``content_md`` 非空的行；空内容不落空文件。
"""

from __future__ import annotations

import argparse
from pathlib import Path

from shared.infrastructure.db.models import Chapter, Video
from shared.infrastructure.db.session import SessionLocal

DEFAULT_OUT_DIR = Path("data/clean")


def _collect(session) -> list[tuple[str, str, str]]:
    """收集 (doc_id, 标题, 正文) 三元组：先章节再视频。"""
    rows: list[tuple[str, str, str]] = []
    for chapter in session.query(Chapter).order_by(Chapter.chapter_id).all():
        content = (chapter.content_md or "").strip()
        if content:
            rows.append((chapter.chapter_id, chapter.title or chapter.chapter_id, content))
    for video in session.query(Video).order_by(Video.video_id).all():
        content = (video.content_md or "").strip()
        if content:
            rows.append((video.video_id, video.title or video.video_id, content))
    return rows


def export(out_dir: Path = DEFAULT_OUT_DIR, *, dry_run: bool = False) -> int:
    """导出全部课件文本，返回写出的文件数。"""
    session = SessionLocal()
    try:
        rows = _collect(session)
    finally:
        session.close()

    out_dir.mkdir(parents=True, exist_ok=True)
    written = 0
    for doc_id, title, content in rows:
        target = out_dir / f"{doc_id}.md"
        head = f"# {title}\n\n"
        if not dry_run:
            target.write_text(head + content + "\n", encoding="utf-8")
        written += 1
        print(f"{'（dry-run）' if dry_run else ''} {target}  {len(content)} 字")
    print(f"共导出 {written} 个课件 Markdown → {out_dir}")
    return written


def main() -> int:
    parser = argparse.ArgumentParser(description="导出数据库课件文本为 data/clean/*.md")
    parser.add_argument("--out-dir", default=str(DEFAULT_OUT_DIR), help="输出目录，默认 data/clean")
    parser.add_argument("--dry-run", action="store_true", help="只打印不写文件")
    args = parser.parse_args()
    export(Path(args.out_dir), dry_run=args.dry_run)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
