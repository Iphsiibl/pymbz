"""课件 PDF -> Markdown 转换器（数据预处理工具，属 teaching_assistant 领域）。

用法：
    python -m contexts.teaching_assistant.infrastructure.pdf_to_markdown \
        --src data/raw --dst data/clean

设计要点：
- 用 PyMuPDF 提取行级文本与字号，识别章节标题并映射为 '#', '##', '###'。
- 标题识别双判据：章节编号（1. / 1.1 / 1.1.1）+ 字号显著大于正文字号。
- 正文按「句末标点 / 标题 / 空行 / 列表符」断段，其余断行合并，避免 PPT 换行割裂句子。
- 过滤纯页码行；保留 ★/•/↓ 等要点符号。
- 不嵌入图片 base64，输出纯文本 Markdown，便于后续切片与向量化。
"""
from __future__ import annotations

import argparse
import json
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf

# 章节编号：1. / 1.1 / 1.1.1 等（限 1~2 位数字，排除 1956/1997 这类年份）
_SECTION_RE = re.compile(r"^\s*(\d{1,2}(?:\.\d{1,2}){0,3})\.?\s+(.+)$")
_SECTION_ONLY_RE = re.compile(r"^\s*(\d{1,2}(?:\.\d{1,2}){0,3})\.?\s*$")
# 中文/英文句子结束标点：遇到则当前段落收尾
_SENT_END = tuple("。！？!?；;：:")
# 要点符号：单独成行时保留为列表
_BULLET_CHARS = ("★", "●", "•", "▪", "◆", "■", "→", "↓", "↑", "✓", "√",
                 "·", "|", "｜", "◦", "‣", "⁃", "►", "▶", "➢")

# PDF 字体缺字产生的替换符：直接清除（多为装饰性 emoji/箭头，正文不丢失）
_REPLACEMENT = "\ufffd"

# Wingdings/Symbol 字体在 PDF 中被提取成私有区（PUA）字符：
#   \uf0b7（实心方块项目符）、\uf0d8（勾/箭头，常被渲染成 Ø）
# 这些字符进入语料后表现为 "Ø删除所有用户" 之类的脏数据，统一清洗成 '•'。
_PUA_BULLET_REPLACEMENTS = {"\uf0b7": "•", "\uf0d8": "•", "\uf0a7": "•"}
# 目录树框线字符（纯装饰，无知识价值）
_BOX_DRAWING_CHARS = set("─│┌┐└┘├┤┬┴┼═║╔╗╚╝╠╣╦╩╬")


@dataclass
class Line:
    text: str
    size: float
    is_bullet: bool = False


@dataclass
class ConvertReport:
    source: str
    target: str
    pages: int = 0
    raw_chars: int = 0
    md_chars: int = 0
    heading_count: int = 0
    replacement_chars: int = 0
    base64_leak: bool = False
    warnings: list[str] = field(default_factory=list)
    ok: bool = True


def _clean_line(s: str) -> str:
    """规范化单行：去控制字符、框线与字体私有区脏字符，保留中文标点。"""
    s = unicodedata.normalize("NFKC", s)
    out: list[str] = []
    for ch in s:
        # 字体私有区项目符：映射成普通 '•'（否则会渲染成 Ø 等怪符号）
        ch = _PUA_BULLET_REPLACEMENTS.get(ch, ch)
        if ch == _REPLACEMENT:  # 字体缺字装饰符，直接丢弃
            continue
        if ch in _BOX_DRAWING_CHARS:  # 目录树框线，纯装饰
            continue
        cat = unicodedata.category(ch)
        if cat == "Co":  # 其余私有区字符：丢弃
            continue
        if cat == "Cc" and ch not in "\t":
            continue
        out.append(ch)
    return "".join(out).strip()


def _extract_lines(page: pymupdf.Page) -> list[Line]:
    data = page.get_text("dict")
    lines: list[Line] = []
    for block in data.get("blocks", []):
        if "lines" not in block:
            continue
        for ln in block["lines"]:
            spans = ln.get("spans", [])
            if not spans:
                continue
            text = _clean_line("".join(s.get("text", "") for s in spans))
            if not text:
                continue
            # 纯页码行：孤立数字（1~3 位）
            if re.fullmatch(r"\d{1,3}", text):
                continue
            # 字号取该行主字号（按字符数加权，避免单个大符号干扰）
            weighted = Counter()
            for s in spans:
                t = s.get("text", "").strip()
                if t:
                    weighted[round(s.get("size", 0), 1)] += len(t)
            size = weighted.most_common(1)[0][0] if weighted else 0.0
            is_bullet = text[0] in _BULLET_CHARS
            # PDF 常把横向排列的多个要点抽到同一行："•A•B•C"。
            # 拆成独立要点行，才能被切成独立切片，不再粘连成一坨脏数据。
            if text.count("•") >= 2:
                for part in text.split("•"):
                    part = part.strip()
                    if part:
                        lines.append(Line(text=f"• {part}", size=size, is_bullet=True))
                continue
            lines.append(Line(text=text, size=size, is_bullet=is_bullet))
    return lines


def _body_size(lines: list[Line]) -> float:
    weighted = Counter()
    for ln in lines:
        weighted[ln.size] += len(ln.text)
    return weighted.most_common(1)[0][0] if weighted else 12.0


_CODE_START_RE = re.compile(r"^\s*(?:#|//|/\*|\*|>>>|\.\.\.)")
_CODE_TOKEN_RE = re.compile(
    r"(?:(?<=\s)|^)(?:def|class|import|from|return|print|await|if|for|while)\b"
    r"|[=(){}\[\]]|->|\"\"\"|'''"
)


def _looks_like_code(text: str) -> bool:
    """识别代码/代码注释行，避免 PDF 里的 '# xxx' 被当成 Markdown 标题。"""
    if _CODE_START_RE.match(text):
        return True
    if text.startswith(("\"", "'", "{", "}", "[", "]", "(", ")")):
        return True
    if _CODE_TOKEN_RE.search(text):
        return True
    return False


def _drop_body_line(text: str) -> bool:
    """清理代码注释、JSON 碎片和明显的可执行代码行；中文正文保留。"""
    t = text.strip()
    if t.startswith("#"):
        return True
    if t.startswith(("\"", "'", "{", "}", "[", "]")):
        return True
    if re.match(r"^(?://|/\*|\*)", t):
        return True
    # 少量明确会污染知识库的 API 调用行（保留一般代码正文，避免过度删减）
    if re.search(r"\b(?:os\.getenv|open)\s*\(", t):
        return True
    return False


def _heading_level(text: str, size: float, body: float) -> int | None:
    """返回标题层级 1/2/3；非标题返回 None。

    判据（保守，避免把 PPT 正文要点误判为标题）：
    A. 带章节编号（如 '1.2 xxx'）：点数+1 为层级（上限 3）。
    B. 无编号但字号显著大于正文（>= body+2.5）且行短（<=32 字）且非列表/句子。
    纯装饰符号行、列表要点行、代码/代码注释行一律不视为标题。
    """
    # 列表/装饰符号行先排除
    if text and text[0] in _BULLET_CHARS:
        return None
    if _looks_like_code(text):
        return None

    m = _SECTION_RE.match(text)
    if m and len(m.group(2)) >= 1 and not m.group(2).startswith(_BULLET_CHARS):
        dots = m.group(1).count(".")
        level = min(dots + 1, 3)
        # 短编号标题（正文要点如 "1，打开git" 用的是中文逗号，不匹配本正则）
        if len(text) <= 60:
            return level
        return None

    # 无编号大字号短行
    if size >= body + 2.5 and len(text) <= 32 and not text.endswith(_SENT_END):
        # 含句读、明显是句子的不算标题
        if "，" in text or "," in text or "。" in text:
            return None
        return 1
    return None


def _strip_heading_number(text: str) -> str:
    m = _SECTION_RE.match(text)
    if m:
        return m.group(2).strip()
    m = _SECTION_ONLY_RE.match(text)
    if m:
        return m.group(1).strip()
    return text.strip()


def convert_pdf(src: Path, dst: Path) -> ConvertReport:
    report = ConvertReport(source=str(src), target=str(dst))
    doc = pymupdf.open(str(src))
    report.pages = len(doc)

    all_lines: list[Line] = []
    for page in doc:
        all_lines.extend(_extract_lines(page))
    doc.close()

    report.raw_chars = sum(len(ln.text) for ln in all_lines)
    body = _body_size(all_lines)

    md_parts: list[str] = [f"# {src.stem}", ""]
    paragraph: list[str] = []

    def flush() -> None:
        if paragraph:
            md_parts.append("".join(paragraph).strip())
            paragraph.clear()
            md_parts.append("")

    for ln in all_lines:
        level = _heading_level(ln.text, ln.size, body)
        if level:
            flush()
            title = _strip_heading_number(ln.text)
            md_parts.append(f"{'#' * level} {title}")
            md_parts.append("")
            report.heading_count += 1
            continue
        if ln.is_bullet:
            flush()
            # 去掉前导装饰符号（可为多个，如 "|-"、"·|"），并清理残留层级短横线
            body_text = ln.text.lstrip("".join(_BULLET_CHARS)).strip()
            body_text = re.sub(r"^[-–—]\s*", "", body_text).strip()
            if body_text:
                md_parts.append(f"- {body_text}")
            continue
        if not ln.text:
            flush()
            continue

        # 明确的代码注释/JSON 碎片不入正文，避免脏数据进入切片与向量库
        if _drop_body_line(ln.text):
            continue

        # 合并断行：上一行以句末标点结尾则先收尾
        if paragraph and paragraph[-1].rstrip().endswith(_SENT_END):
            flush()
        paragraph.append(ln.text)
    flush()

    md = "\n".join(md_parts)
    md = re.sub(r"\n{3,}", "\n\n", md).strip() + "\n"
    report.md_chars = len(md)
    report.replacement_chars = md.count(_REPLACEMENT)
    report.base64_leak = "base64," in md

    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(md, encoding="utf-8")

    # 校验
    if report.md_chars < 100:
        report.warnings.append("正文过短（<100 字符），疑似提取失败")
    if report.replacement_chars > 0:
        report.warnings.append(f"含 {report.replacement_chars} 个乱码替换符 U+FFFD")
    if report.base64_leak:
        report.warnings.append("残留 base64 图片数据")
    if report.heading_count == 0:
        report.warnings.append("未识别到章节标题，可能影响按标题切块")
    ratio = report.md_chars / report.raw_chars if report.raw_chars else 0
    if ratio < 0.5:
        report.warnings.append(f"MD/原文字符比过低（{ratio:.2f}），疑似内容丢失")
    report.ok = not report.warnings
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="课件 PDF 批量转 Markdown")
    parser.add_argument("--src", default="data/raw", help="源 PDF 目录")
    parser.add_argument("--dst", default="data/clean", help="输出 Markdown 目录")
    parser.add_argument("--report", default="data/clean/_conversion_report.json", help="校验报告输出路径")
    args = parser.parse_args()

    src = Path(args.src)
    dst = Path(args.dst)
    dst.mkdir(parents=True, exist_ok=True)

    reports: list[ConvertReport] = []
    for pdf in sorted(src.glob("*.pdf")):
        reports.append(convert_pdf(pdf, dst / f"{pdf.stem}.md"))

    payload = {
        "total": len(reports),
        "ok": sum(1 for r in reports if r.ok),
        "failed": sum(1 for r in reports if not r.ok),
        "items": [r.__dict__ for r in reports],
    }
    report_path = Path(args.report)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"转换完成：{payload['ok']}/{payload['total']} 通过校验")
    for r in reports:
        flag = "OK" if r.ok else "WARN"
        print(f"  [{flag}] {Path(r.source).name}: 页{r.pages} 原文{r.raw_chars}字 -> MD {r.md_chars}字 标题{r.heading_count} {'; '.join(r.warnings)}")
    print(f"报告：{report_path}")


if __name__ == "__main__":
    main()
