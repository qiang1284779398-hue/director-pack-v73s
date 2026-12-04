#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Machine Signal Layer (MSL): deterministic, read-only chapter text measurements.

No model, API, network access, third-party dependency, quality score, or verdict.
Python 3.9+
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import statistics
import sys
import unicodedata
from pathlib import Path
from typing import Any, Dict, Iterable, List, Sequence, Tuple

VERSION = "1.0.0"
CHAPTER_HEADING = re.compile(
    # Require a heading-like standalone line. Sentence-ending punctuation
    # prevents prose such as “第二章正文。” from being split as a chapter.
    r"^\s*(?:第[零〇一二三四五六七八九十百千万两0-9]+章[^\n。！？!?；;…]*|Chapter\s+\d+[^\n.!?;…]*)\s*$",
    re.IGNORECASE,
)
QUOTE_SPAN = re.compile(r"“[^”]*”|‘[^’]*’|「[^」]*」|『[^』]*』|\"[^\"\n]*\"")
QUOTE_PAIRS = (("“", "”"), ("‘", "’"), ("「", "」"), ("『", "』"), ('"', '"'))
SCALAR_METRICS = (
    "nonspace_chars",
    "cjk_chars",
    "line_count",
    "sentence_count",
    "paragraph_count",
    "quoted_span_count",
    "quoted_text_share",
    "unmatched_quote_count",
    "punctuation_count",
    "punctuation_share",
)


def normalize_text(text: str) -> str:
    return text.replace("\ufeff", "").replace("\r\n", "\n").replace("\r", "\n")


def decode_bytes(raw: bytes) -> Tuple[str, str]:
    for encoding in ("utf-8-sig", "gb18030", "big5"):
        try:
            return raw.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace"), "utf-8-replace"


def content_length(text: str) -> int:
    """Count visible non-whitespace, non-punctuation code points."""
    return sum(
        1 for char in text
        if not char.isspace() and not unicodedata.category(char).startswith("P")
    )


def quantile(values: Sequence[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(float(v) for v in values)
    if len(ordered) == 1:
        return ordered[0]
    position = (len(ordered) - 1) * q
    lower = int(math.floor(position))
    upper = int(math.ceil(position))
    fraction = position - lower
    return ordered[lower] * (1.0 - fraction) + ordered[upper] * fraction


def distribution(values: Sequence[int | float]) -> Dict[str, Any]:
    if not values:
        return {
            "count": 0, "mean": None, "median": None, "p25": None,
            "p75": None, "iqr": None, "mad": None, "min": None, "max": None,
        }
    nums = [float(v) for v in values]
    med = statistics.median(nums)
    p25 = quantile(nums, 0.25)
    p75 = quantile(nums, 0.75)
    return {
        "count": len(nums),
        "mean": round(statistics.mean(nums), 3),
        "median": round(med, 3),
        "p25": round(p25, 3) if p25 is not None else None,
        "p75": round(p75, 3) if p75 is not None else None,
        "iqr": round(p75 - p25, 3) if p25 is not None and p75 is not None else None,
        "mad": round(statistics.median([abs(v - med) for v in nums]), 3),
        "min": round(min(nums), 3),
        "max": round(max(nums), 3),
    }


def sentence_spans(text: str) -> List[Tuple[int, int]]:
    """Return sentence spans; end punctuation and closing quotes stay together."""
    terminals = set("。！？!?；;.…")
    closers = set("”’」』\"）】)]")
    spans: List[Tuple[int, int]] = []
    start = 0
    index = 0
    while index < len(text):
        if text[index] not in terminals:
            index += 1
            continue
        end = index + 1
        while end < len(text) and text[end] in terminals:
            end += 1
        while end < len(text) and text[end] in closers:
            end += 1
        if text[start:end].strip():
            spans.append((start, end))
        start = end
        index = end
    if text[start:].strip():
        spans.append((start, len(text)))
    return spans


def split_sentences(text: str) -> List[str]:
    return [text[start:end].strip() for start, end in sentence_spans(text)]


def split_paragraphs(text: str, mode: str) -> List[str]:
    if mode == "line":
        return [line.strip() for line in text.splitlines() if line.strip()]
    blocks = re.split(r"\n\s*\n+", text.strip()) if text.strip() else []
    return [block.strip() for block in blocks if block.strip()]


def quote_spans(text: str) -> List[Tuple[int, int]]:
    return [(match.start(), match.end()) for match in QUOTE_SPAN.finditer(text)]


def unmatched_quote_count(text: str) -> int:
    total = 0
    for opening, closing in QUOTE_PAIRS:
        if opening == closing:
            total += text.count(opening) % 2
        else:
            total += abs(text.count(opening) - text.count(closing))
    return total


def cjk_count(text: str) -> int:
    return sum(
        1 for char in text
        if "\u3400" <= char <= "\u4dbf"
        or "\u4e00" <= char <= "\u9fff"
        or "\uf900" <= char <= "\ufaff"
    )


def segment_profile(text: str, spans: Sequence[Tuple[int, int]]) -> Dict[str, Any]:
    if not text:
        return {"nonspace_chars": 0, "sentence_count": 0, "quoted_text_share": 0.0}
    quoted_mask = [False] * len(text)
    for start, end in spans:
        for idx in range(start + 1, max(start + 1, end - 1)):
            if not text[idx].isspace():
                quoted_mask[idx] = True

    result: Dict[str, Any] = {}
    length = len(text)
    for label, start, end in (
        ("front", 0, length // 3),
        ("middle", length // 3, (2 * length) // 3),
        ("back", (2 * length) // 3, length),
    ):
        piece = text[start:end]
        visible = sum(1 for c in piece if not c.isspace())
        quoted = sum(1 for idx in range(start, end) if quoted_mask[idx])
        result[label] = {
            "nonspace_chars": visible,
            "sentence_count": sum(1 for a, b in sentence_spans(text) if start <= (a + b) // 2 < end),
            "quoted_text_share": round(quoted / max(1, visible), 4),
        }
    return result


def measure_chapter(
    text: str,
    chapter_id: str,
    source_name: str,
    source_encoding: str,
    paragraph_mode: str,
    source_sha256: str,
) -> Dict[str, Any]:
    body = normalize_text(text)
    sentences = split_sentences(body)
    paragraphs = split_paragraphs(body, paragraph_mode)
    sentence_lengths = [content_length(sentence) for sentence in sentences]
    paragraph_lengths = [content_length(paragraph) for paragraph in paragraphs]
    spans = quote_spans(body)

    nonspace_chars = sum(1 for char in body if not char.isspace())
    quoted_chars = sum(
        1 for start, end in spans for char in body[start + 1:end - 1] if not char.isspace()
    )
    punctuation_count = sum(1 for char in body if unicodedata.category(char).startswith("P"))
    line_count = sum(1 for line in body.splitlines() if line.strip())
    unmatched = unmatched_quote_count(body)
    warnings: List[str] = []
    if nonspace_chars < 200:
        warnings.append("文本少于200个非空白字符：只提供原始计数，不适合跨章解释。")
    if len(sentences) < 5:
        warnings.append("句子样本少于5：句长分布代表性有限。")
    if len(paragraphs) < 3:
        warnings.append("段落样本少于3：段落长度分布代表性有限。")
    if not re.search(r"[。！？!?；;]", body):
        warnings.append("未识别到常见句末标点：句子切分结果可能偏低。")
    if unmatched:
        warnings.append("存在未配对引号：引号包围文本比例可能低估或失真。")

    return {
        "schema_version": VERSION,
        "chapter_id": chapter_id,
        "source_name": source_name,
        "source_encoding": source_encoding,
        "paragraph_mode": paragraph_mode,
        "chapter_text_sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
        "source_file_sha256": source_sha256,
        "metrics": {
            "nonspace_chars": nonspace_chars,
            "cjk_chars": cjk_count(body),
            "line_count": line_count,
            "sentence_count": len(sentences),
            "paragraph_count": len(paragraphs),
            "sentence_length": distribution(sentence_lengths),
            "paragraph_length": distribution(paragraph_lengths),
            "quoted_span_count": len(spans),
            "quoted_text_share": round(quoted_chars / max(1, nonspace_chars), 4),
            "unmatched_quote_count": unmatched,
            "punctuation_count": punctuation_count,
            "punctuation_share": round(punctuation_count / max(1, nonspace_chars), 4),
            "position_profile": segment_profile(body, spans),
        },
        "limitations": warnings,
    }


def chapter_heading_splits(text: str) -> List[Tuple[str, str]]:
    lines = text.splitlines(keepends=True)
    headings: List[Tuple[int, str, int]] = []
    offset = 0
    for line_index, line in enumerate(lines):
        if CHAPTER_HEADING.match(line.rstrip("\n")):
            headings.append((offset, line.strip(), line_index))
        offset += len(line)
    if not headings:
        return [("chapter_0001", text)]

    chunks: List[Tuple[str, str]] = []
    first_start = 0
    if headings[0][0] > 0 and text[:headings[0][0]].strip():
        # Preserve any prologue/front matter by attaching it to chapter one.
        first_start = 0
    for i, (_, title, line_index) in enumerate(headings):
        body_start = sum(len(line) for line in lines[: line_index + 1])
        if i + 1 < len(headings):
            next_line = headings[i + 1][2]
            body_end = sum(len(line) for line in lines[:next_line])
        else:
            body_end = len(text)
        body = text[first_start:headings[0][0]] + text[body_start:body_end] if i == 0 and first_start == 0 else text[body_start:body_end]
        chunks.append((title or f"chapter_{i + 1:04d}", body))
    return chunks


def natural_key(path: Path) -> List[Any]:
    return [int(part) if part.isdigit() else part.casefold()
            for part in re.split(r"(\d+)", path.name)]


def strip_leading_chapter_heading(text: str) -> str:
    """Remove a first non-empty line that is clearly a chapter heading."""
    lines = text.splitlines(keepends=True)
    for index, line in enumerate(lines):
        if not line.strip():
            continue
        if CHAPTER_HEADING.match(line.rstrip("\r\n")):
            return "".join(lines[:index] + lines[index + 1:])
        break
    return text


def load_inputs(input_path: Path) -> List[Tuple[str, str, str, str, str]]:
    """Return chapter_id, source_name, encoding, chapter_text, raw source SHA-256."""
    if input_path.is_file():
        raw = input_path.read_bytes()
        decoded, encoding = decode_bytes(raw)
        source_hash = hashlib.sha256(raw).hexdigest()
        chapters = chapter_heading_splits(decoded)
        if len(chapters) == 1:
            return [(input_path.stem, input_path.name, encoding, chapters[0][1], source_hash)]
        return [
            (f"chapter_{index:04d}", input_path.name, encoding, chapter_text, source_hash)
            for index, (_, chapter_text) in enumerate(chapters, 1)
        ]
    if input_path.is_dir():
        files = sorted(
            (item for item in input_path.rglob("*.txt") if item.is_file()),
            key=lambda item: natural_key(item.relative_to(input_path)),
        )
        loaded: List[Tuple[str, str, str, str, str]] = []
        for index, path in enumerate(files, 1):
            raw = path.read_bytes()
            decoded, encoding = decode_bytes(raw)
            decoded = strip_leading_chapter_heading(decoded)
            source_hash = hashlib.sha256(raw).hexdigest()
            loaded.append((f"chapter_{index:04d}", path.relative_to(input_path).as_posix(), encoding, decoded, source_hash))
        return loaded
    raise FileNotFoundError(f"输入路径不存在：{input_path}")


BASELINE_FIELDS = (
    "nonspace_chars",
    "paragraph_count",
    "quoted_text_share",
    "punctuation_share",
    "paragraph_length.median",
)


def metric_value(metrics: Dict[str, Any], path: str) -> float | None:
    value: Any = metrics
    for part in path.split("."):
        value = value.get(part) if isinstance(value, dict) else None
    return float(value) if isinstance(value, (int, float)) else None


def attach_prior_comparison(
    chapter: Dict[str, Any],
    prior_chapters: Sequence[Dict[str, Any]],
    window_size: int = 20,
    minimum_prior: int = 5,
) -> None:
    """Attach descriptive deltas only; deliberately creates no alert or threshold."""
    prior = list(prior_chapters[-window_size:])
    comparison: Dict[str, Any] = {
        "method": "prior_rolling_median_and_MAD_descriptive_only",
        "window_size": window_size,
        "minimum_prior": minimum_prior,
        "prior_n": len(prior),
        "status": "ready" if len(prior) >= minimum_prior else "insufficient_prior",
        "fields": {},
    }
    if len(prior) < minimum_prior:
        chapter["relative_to_prior"] = comparison
        return

    for path in BASELINE_FIELDS:
        current = metric_value(chapter["metrics"], path)
        previous = [
            value for item in prior
            if (value := metric_value(item["metrics"], path)) is not None
        ]
        if current is None or not previous:
            comparison["fields"][path] = None
            continue
        base_median = float(statistics.median(previous))
        base_mad = float(statistics.median([abs(value - base_median) for value in previous]))
        delta = current - base_median
        comparison["fields"][path] = {
            "current": round(current, 4),
            "prior_median": round(base_median, 4),
            "prior_MAD": round(base_mad, 4),
            "delta_from_prior_median": round(delta, 4),
            "percent_from_prior_median": (
                round(delta / base_median * 100, 2) if base_median != 0 else None
            ),
        }
    chapter["relative_to_prior"] = comparison


def aggregate_cycle(chapters: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    summary: Dict[str, Any] = {}
    for key in SCALAR_METRICS:
        values = [chapter["metrics"][key] for chapter in chapters]
        summary[key] = distribution(values)
    summary["sentence_length_median"] = distribution([
        chapter["metrics"]["sentence_length"]["median"]
        for chapter in chapters if chapter["metrics"]["sentence_length"]["median"] is not None
    ])
    summary["sentence_length_iqr"] = distribution([
        chapter["metrics"]["sentence_length"]["iqr"]
        for chapter in chapters if chapter["metrics"]["sentence_length"]["iqr"] is not None
    ])
    summary["paragraph_length_median"] = distribution([
        chapter["metrics"]["paragraph_length"]["median"]
        for chapter in chapters if chapter["metrics"]["paragraph_length"]["median"] is not None
    ])
    summary["paragraph_length_iqr"] = distribution([
        chapter["metrics"]["paragraph_length"]["iqr"]
        for chapter in chapters if chapter["metrics"]["paragraph_length"]["iqr"] is not None
    ])
    return summary


def render_markdown(chapters: Sequence[Dict[str, Any]], summary: Dict[str, Any], paragraph_mode: str) -> str:
    lines = [
        "# 机器信号层周期测量报告",
        "",
        f"- 版本：MSL {VERSION}",
        f"- 章节数：{len(chapters)}",
        f"- 段落模式：{paragraph_mode}",
        "- 本报告没有质量总分、合格线或自动改稿结论。",
        "",
        "## 逐章原始测量",
        "",
        "| 章节 | 非空白字符 | 汉字数 | 句数 | 段落数 | 引号包围文本比例 | 句长中位数 | 句长IQR |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for chapter in chapters:
        m = chapter["metrics"]
        sl = m["sentence_length"]
        lines.append(
            f"| {chapter['chapter_id']} | {m['nonspace_chars']} | {m['cjk_chars']} | "
            f"{m['sentence_count']} | {m['paragraph_count']} | {m['quoted_text_share']:.1%} | "
            f"{sl['median'] if sl['median'] is not None else '—'} | "
            f"{sl['iqr'] if sl['iqr'] is not None else '—'} |"
        )
    lines.extend([
        "",
        "## 相对本书前序章节参照（仅显示差值，不做异常判决）",
        "",
        "| 章节 | 参照章数 | 篇幅差值 | 段落数差值 | 引号包围比例差值 | 段落长度中位数差值 |",
        "|---|---:|---:|---:|---:|---:|",
    ])
    for chapter in chapters:
        comparison = chapter.get("relative_to_prior", {})
        fields = comparison.get("fields", {})
        def delta_text(key: str, percent: bool = False) -> str:
            value = fields.get(key)
            if not value:
                return "—"
            delta = value["delta_from_prior_median"]
            if percent and value["percent_from_prior_median"] is not None:
                return f"{delta:+.2f} ({value['percent_from_prior_median']:+.1f}%)"
            return f"{delta:+.2f}"
        lines.append(
            f"| {chapter['chapter_id']} | {comparison.get('prior_n', 0)} | "
            f"{delta_text('nonspace_chars', True)} | {delta_text('paragraph_count')} | "
            f"{delta_text('quoted_text_share')} | {delta_text('paragraph_length.median')} |"
        )
    lines.extend(["", "## 本周期分布（不是评分）", ""])
    for key, value in summary.items():
        lines.append(
            f"- **{key}**：n={value['count']}，median={value['median']}，"
            f"p25={value['p25']}，p75={value['p75']}，min={value['min']}，max={value['max']}"
        )
    lines.extend(["", "## 样本限制", ""])
    warning_rows = [
        f"- {chapter['chapter_id']}：{warning}"
        for chapter in chapters for warning in chapter["limitations"]
    ]
    lines.extend(warning_rows or ["- 未触发基础样本限制提示。"])
    lines.extend([
        "",
        "## 解释边界",
        "",
        "引号包围文本不等于对白占比；字符/句子/段落分布不表示质量高低；本工具不识别冲突、情绪、代价、爽点、人物声音或计划兑现。",
        "异常趋势、同义复读、句式漂移等判断由既有探测器负责。本报告只提供原始测量数据。",
        "",
    ])
    return "\n".join(lines)


def ensure_output_is_separate(input_path: Path, output_path: Path) -> None:
    if input_path.is_dir():
        try:
            output_path.resolve().relative_to(input_path.resolve())
        except ValueError:
            return
        raise ValueError("输出目录不能放在输入目录内部，以免下次运行把报告当作输入。")
    if input_path.is_file() and output_path.resolve() == input_path.resolve():
        raise ValueError("输出目录不能覆盖输入文件。")


def run(input_path: Path, output_path: Path, paragraph_mode: str) -> Dict[str, Any]:
    ensure_output_is_separate(input_path, output_path)
    loaded = load_inputs(input_path)
    if not loaded:
        raise ValueError("输入目录中没有找到TXT章节文件。")
    output_path.mkdir(parents=True, exist_ok=True)
    chapters_dir = output_path / "chapters"
    chapters_dir.mkdir(parents=True, exist_ok=True)
    for stale_file in chapters_dir.glob("chapter_*.json"):
        stale_file.unlink()

    chapter_results: List[Dict[str, Any]] = []
    for index, (chapter_id, source_name, encoding, chapter_text, source_hash) in enumerate(loaded, 1):
        result = measure_chapter(
            chapter_text, chapter_id, source_name, encoding,
            paragraph_mode, source_hash,
        )
        attach_prior_comparison(result, chapter_results)
        chapter_results.append(result)
        target = chapters_dir / f"chapter_{index:04d}.json"
        target.write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    summary = aggregate_cycle(chapter_results)
    report = {
        "schema_version": VERSION,
        "tool": "Machine Signal Layer",
        "paragraph_mode": paragraph_mode,
        "chapter_count": len(chapter_results),
        "cycle_summary": summary,
        "chapters": chapter_results,
        "interpretation": {
            "has_quality_score": False,
            "has_pass_threshold": False,
            "has_auto_verdict": False,
            "reads_plan_or_P_ledger": False,
            "writes_to_source": False,
        },
    }
    (output_path / "cycle_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (output_path / "cycle_report.md").write_text(
        render_markdown(chapter_results, summary, paragraph_mode),
        encoding="utf-8",
    )
    return report


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="逐章文本形态测量；不评分、不联网、只读正文。"
    )
    parser.add_argument("input", help="单个TXT文件或章节TXT目录")
    parser.add_argument("-o", "--output", default="./MSL_report", help="独立输出目录")
    parser.add_argument(
        "--paragraph-mode", choices=("blank", "line"), default="blank",
        help="blank=空行分段；line=每个非空行分段",
    )
    args = parser.parse_args(argv)
    try:
        report = run(Path(args.input), Path(args.output), args.paragraph_mode)
    except Exception as exc:
        print(f"MSL error: {exc}", file=sys.stderr)
        return 2
    print(
        f"完成：{report['chapter_count']}章；报告写入 {Path(args.output).resolve()}；"
        "无评分、无门禁、无正文改写。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
