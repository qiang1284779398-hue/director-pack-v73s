#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""NovelScore X — ULF-backed, read-only structural evidence diagnostics.

This tool does NOT create a second ledger and does NOT gate publication.
It first replays the authoritative ULF chain through ledger.load_and_replay,
then scores only properties that are mechanically observable from committed
chapter events and the exact published text. Literary qualities that cannot
be proven from these records are explicitly marked UNMEASURED.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter
from pathlib import Path

import ledger

VERSION = "NSX-ULF-1.0"


def _read_chapter(root: Path, chapter: int):
    base = root / "ledger" / "ulf"
    event_path = ledger.chapter_change_path(base, chapter)
    doc = ledger.read_json(event_path)
    body_path = ledger.chapter_file(root, chapter)
    body = body_path.read_text(encoding="utf-8")
    return doc, body, event_path, body_path


def _event_diagnostics(events: list[dict], body: str) -> dict:
    if not events:
        return {
            "event_count": 0, "anchor_rate": 1.0,
            "causal_documentation_rate": 1.0, "state_transition_rate": 1.0,
            "world_dimension_breadth": 0.0, "event_kind_diversity": 0.0,
            "anchor_missing": [], "causal_weak": [], "kind_counts": {},
            "changed_dimensions": [], "character_paths": 0,
        }
    anchors_ok = 0
    anchor_missing = []
    causal_ok = 0
    causal_weak = []
    transitions_ok = 0
    dimensions = set()
    kinds = Counter()
    character_paths = set()
    for ev in events:
        eid = ev.get("id", "?")
        kinds[ev.get("kind", "unknown")] += 1
        evidence = ev.get("evidence") or {}
        anchor = evidence.get("anchor", "")
        if isinstance(anchor, str) and anchor and anchor in body:
            anchors_ok += 1
        else:
            anchor_missing.append(eid)
        causality = ev.get("causality") or {}
        explanation = causality.get("explanation", "")
        mode = causality.get("mode")
        if mode in {"autonomous", "triggered", "natural"} and isinstance(explanation, str) and len(explanation.strip()) >= 8:
            causal_ok += 1
        else:
            causal_weak.append(eid)
        if ev.get("op") == "delete" or ev.get("before") != ev.get("after"):
            transitions_ok += 1
        path = ev.get("path", "")
        parts = [p for p in path.split("/") if p]
        if parts:
            dimensions.add(parts[0])
        if len(parts) >= 2 and parts[0] == "characters":
            character_paths.add(parts[1])
    total = sum(kinds.values())
    if len(kinds) <= 1:
        diversity = 0.0
    else:
        entropy = -sum((n / total) * math.log(n / total) for n in kinds.values())
        diversity = entropy / math.log(len(kinds))
    tracked = {"characters", "items", "locations", "relationships", "timeline", "world_facts"}
    breadth = min(1.0, len(dimensions & tracked) / 5.0)
    return {
        "event_count": total,
        "anchor_rate": anchors_ok / total,
        "causal_documentation_rate": causal_ok / total,
        "state_transition_rate": transitions_ok / total,
        "world_dimension_breadth": breadth,
        "event_kind_diversity": diversity,
        "anchor_missing": anchor_missing,
        "causal_weak": causal_weak,
        "kind_counts": dict(sorted(kinds.items())),
        "changed_dimensions": sorted(dimensions),
        "character_paths": len(character_paths),
    }


def _score(metrics: dict) -> dict:
    parts = {
        "正文锚点可定位": (metrics["anchor_rate"], 30),
        "因果说明可追溯": (metrics["causal_documentation_rate"], 30),
        "状态变化有记录": (metrics["state_transition_rate"], 20),
        "世界状态触及面": (metrics["world_dimension_breadth"], 10),
        "事件类型多样度": (metrics["event_kind_diversity"], 10),
    }
    detail = {name: {"score": round(value * 100, 1), "weight": weight,
                     "weighted": round(value * weight, 2)}
              for name, (value, weight) in parts.items()}
    total = round(sum(x["weighted"] for x in detail.values()), 2)
    return {"index_name": "结构证据指数（非小说质量分）", "score": total,
            "dimensions": detail}


def build_report(project: Path, chapter: int | None = None) -> dict:
    root = project.expanduser().resolve()
    replay = ledger.load_and_replay(root, check_live_views=True)
    first = replay["base_chapter"] + 1
    last = replay["chapter"] if chapter is None else chapter
    if last < first or last > replay["chapter"]:
        raise ValueError(f"评分章号必须在已提交范围 {first}–{replay['chapter']} 内")
    reports = []
    all_events = 0
    for ch in range(first, last + 1):
        doc, body, event_path, body_path = _read_chapter(root, ch)
        events = doc.get("events", [])
        metrics = _event_diagnostics(events, body)
        score = _score(metrics)
        commit = ledger.read_json(ledger.chapter_commit_path(root / "ledger" / "ulf", ch))
        reports.append({
            "chapter": ch,
            "published_path": body_path.relative_to(root).as_posix(),
            "events_path": event_path.relative_to(root).as_posix(),
            "event_count": len(events),
            "event_kinds": metrics["kind_counts"],
            "metrics": metrics,
            "structural_evidence_index": score,
            "ulf_root": commit.get("root"),
        })
        all_events += len(events)
    weighted = sum(x["structural_evidence_index"]["score"] * max(1, x["event_count"])
                   for x in reports) / sum(max(1, x["event_count"]) for x in reports)
    return {
        "schema": "novelscore-x-ulf-report-v1",
        "engine_version": VERSION,
        "mode": "READ_ONLY_DIAGNOSTIC",
        "project": root.name,
        "ulf": {"chapter": replay["chapter"], "base_chapter": replay["base_chapter"],
                "root": replay["root"], "state_hash": replay["state_hash"],
                "committed_chapters": replay["committed_chapters"]},
        "range": {"from": first, "to": last},
        "summary": {"chapters_scored": len(reports), "events_scored": all_events,
                    "weighted_structural_evidence_index": round(weighted, 2)},
        "chapters": reports,
        "unmeasured": ["读者是否觉得好看", "情绪感染力", "人物魅力", "冲突张力", "原创性", "节奏与可读性", "爽点是否真正兑现"],
        "boundary": "本指数只衡量ULF已登记事件的结构证据可审计性；不等于小说质量、读者评分或发布通过线。只读，不写账、不改正文、不改变原门禁。",
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--project", required=True, help="小说项目目录")
    ap.add_argument("--chapter", type=int, help="只评估指定的已提交章节；默认评估全部已提交章节")
    ap.add_argument("--json", help="可选：将报告写入项目目录之外或临时目录中的指定路径")
    args = ap.parse_args(argv)
    try:
        report = build_report(Path(args.project), args.chapter)
        rendered = json.dumps(report, ensure_ascii=False, indent=2)
        if args.json:
            out = Path(args.json).expanduser().resolve()
            root = Path(args.project).expanduser().resolve()
            try:
                out.relative_to(root)
            except ValueError:
                pass
            else:
                raise ValueError("报告文件必须写到项目目录之外，避免污染ULF已绑定视图")
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(rendered + "\n", encoding="utf-8")
            print(f"NSX_REPORT｜{out}")
        print(f"NSX_PASS｜结构证据指数={report['summary']['weighted_structural_evidence_index']}｜"
              f"章节={report['summary']['chapters_scored']}｜事件={report['summary']['events_scored']}｜只读诊断")
        print("UNMEASURED｜" + "、".join(report["unmeasured"]))
        print(rendered)
        return 0
    except (ledger.LedgerError, OSError, ValueError, KeyError, TypeError) as exc:
        print(f"NSX_BLOCK｜未评分；ULF原链或输入不满足要求：{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
