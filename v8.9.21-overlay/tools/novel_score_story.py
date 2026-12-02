#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""NovelScore Story Review — two-pass semantic chapter review.

This is deliberately separate from ULF structural evidence diagnostics.
The blind pass sees chapter prose only; the adversarial pass challenges its
scores. A missing model/API is NOT_EVALUATED, never a fabricated zero/score.
"""
from __future__ import annotations
import argparse, hashlib, json, os, re, sys, urllib.error, urllib.request
from pathlib import Path
from typing import Any

VERSION = "NS-STORY-1.0"
DIMENSIONS = [
    ("opening", "开篇吸引力", "开头是否迅速建立兴趣、问题或期待"),
    ("conflict", "冲突压力", "目标、阻力、风险是否具体且持续升级"),
    ("choice", "人物主动选择", "人物是否作出有代价、有性格依据的选择"),
    ("causality", "因果推进", "事件是否由前因推动，结果是否改变后续"),
    ("cost", "代价与风险", "行动是否付出真实代价，风险是否可信"),
    ("scene", "场景表现", "是否有可感知的动作、空间、细节，而非说明文"),
    ("emotion", "情绪感染力", "情绪是否由事件、行为和细节产生"),
    ("payoff", "兑现与回报", "承诺、铺垫、期待是否得到有效兑现"),
    ("novelty", "新鲜感", "是否避免套路化表达，产生具体的新信息或反转"),
    ("retention", "追读动力", "章末是否留下有意义的悬念、变化或行动压力"),
]
DIMENSION_KEYS = {x[0] for x in DIMENSIONS}


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _extract_json(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^\`\`\`(?:json)?\s*|\s*\`\`\`$", "", text, flags=re.I)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("模型输出中没有 JSON 对象")
    obj = json.loads(text[start:end + 1])
    if not isinstance(obj, dict):
        raise ValueError("模型输出不是 JSON 对象")
    return obj


def validate_review(obj: dict, body: str, pass_name: str) -> dict:
    dims = obj.get("dimensions")
    if not isinstance(dims, dict) or set(dims) != DIMENSION_KEYS:
        raise ValueError("评分维度缺失或多出字段")
    cleaned = {}
    for key, _, _ in DIMENSIONS:
        item = dims[key]
        if not isinstance(item, dict):
            raise ValueError(f"{key} 必须是对象")
        score = item.get("score")
        if isinstance(score, bool) or not isinstance(score, (int, float)) or not 0 <= score <= 10:
            raise ValueError(f"{key}.score 必须为 0–10")
        evidence = item.get("evidence")
        if not isinstance(evidence, list) or not evidence:
            raise ValueError(f"{key} 缺少原文证据")
        verified = []
        for q in evidence:
            if not isinstance(q, str) or len(q.strip()) < 4 or q not in body:
                raise ValueError(f"{key} 的证据引文无法在正文精确定位")
            verified.append(q)
        reason = item.get("reason", "")
        if not isinstance(reason, str) or len(reason.strip()) < 4:
            raise ValueError(f"{key} 缺少评分理由")
        cleaned[key] = {"score": round(float(score), 1), "evidence": verified[:3],
                        "reason": reason.strip()[:1200]}
    total = round(sum(x["score"] for x in cleaned.values()) / len(cleaned) * 10, 1)
    return {"pass": pass_name, "score": total, "dimensions": cleaned,
            "strengths": _strings(obj.get("strengths", [])),
            "weaknesses": _strings(obj.get("weaknesses", [])),
            "revision_actions": _strings(obj.get("revision_actions", []))}


def _strings(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(x).strip()[:600] for x in value if str(x).strip()][:12]


def _prompt_blind(body: str) -> str:
    schema = {k: {"score": 0, "evidence": ["正文中连续且逐字一致的原句"], "reason": "具体理由"} for k, _, _ in DIMENSIONS}
    rubric = "\n".join(f"- {k}（{name}）：{desc}" for k, name, desc in DIMENSIONS)
    return f"""你是严格的中文类型小说盲审读者。只评估下面这一章正文，不得假设未提供的前情，不得因为作者意图、规则数量或账本完整而加分。不要替作者补全缺失情节。分数0-10，5为勉强成立，7为明显有效，9为极强且少见。每项必须给出至少一段逐字摘自正文的证据，证据必须连续、精确，不得改写。证据只能证明该项实际表现，不能用空泛评价代替。若某项在本章无从判断，按本章呈现不足评分并说明，不要猜测。
十项：
{rubric}
只输出 JSON，不要 Markdown。结构必须为：
{{"dimensions":{json.dumps(schema, ensure_ascii=False)},"strengths":["..."],"weaknesses":["..."],"revision_actions":["具体可执行的改稿动作"]}}
正文开始：
{body}"""


def _prompt_adversarial(body: str, first: dict) -> str:
    return f"""你是反方审稿人。你不负责鼓励作者，而要寻找第一轮评分的高估、证据错配和遗漏缺陷。你只能依据本章正文。逐项复核10项评分：若分数偏高必须下调；只有找到正文中确切的反证，才可维持或上调。不得因措辞漂亮而忽略因果断裂、人物被剧情推着走、代价虚化、说明文代替场景、铺垫未兑现等问题。每项仍须提供正文逐字原句作为证据，理由必须解释为何该分数成立。输出与第一轮相同的 JSON 结构，十项键不可缺。
第一轮结果：
{json.dumps(first, ensure_ascii=False)}
正文：
{body}"""


def call_model(prompt: str) -> str:
    base = os.environ.get("NOVELSCORE_BASE_URL", "").rstrip("/")
    key = os.environ.get("NOVELSCORE_API_KEY", "")
    model = os.environ.get("NOVELSCORE_MODEL", "")
    if not base or not key or not model:
        raise RuntimeError("缺少 NOVELSCORE_BASE_URL / NOVELSCORE_API_KEY / NOVELSCORE_MODEL")
    url = base if base.endswith("/chat/completions") else base + "/chat/completions"
    payload = {"model": model, "temperature": 0.1,
               "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request(url, data=json.dumps(payload).encode(),
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
        method="POST")
    try:
        with urllib.request.urlopen(req, timeout=180) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:1000]
        raise RuntimeError(f"模型 API HTTP {exc.code}: {detail}") from exc
    return data["choices"][0]["message"]["content"]


def review_chapter(chapter: int, body: str) -> dict:
    first_raw = call_model(_prompt_blind(body))
    first = validate_review(_extract_json(first_raw), body, "blind")
    second_raw = call_model(_prompt_adversarial(body, first))
    second = validate_review(_extract_json(second_raw), body, "adversarial")
    # Conservative aggregation: adversarial pass may lower the blind score;
    # an uplift is capped at +0.5 so a friendly second pass cannot inflate it.
    final_dims = {}
    for key, _, _ in DIMENSIONS:
        a, b = first["dimensions"][key], second["dimensions"][key]
        score = min(b["score"], a["score"] + 0.5)
        final_dims[key] = {"score": round(score, 1),
            "blind_score": a["score"], "adversarial_score": b["score"],
            "evidence": b["evidence"], "reason": b["reason"]}
    return {"chapter": chapter, "status": "EVALUATED",
            "score": round(sum(x["score"] for x in final_dims.values()) / 10 * 10, 1),
            "dimensions": final_dims, "strengths": first["strengths"],
            "weaknesses": second["weaknesses"] or first["weaknesses"],
            "revision_actions": second["revision_actions"] or first["revision_actions"]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--project", required=True)
    ap.add_argument("--chapter", type=int, help="默认评估所有已提交章节")
    ap.add_argument("--json", required=True, help="报告路径；必须位于项目目录之外")
    args = ap.parse_args(argv)
    try:
        import ledger
        root = Path(args.project).expanduser().resolve()
        out = Path(args.json).expanduser().resolve()
        try: out.relative_to(root)
        except ValueError: pass
        else: raise ValueError("报告必须写到项目目录之外")
        replay = ledger.load_and_replay(root, check_live_views=True)
        first_ch = replay["base_chapter"] + 1
        last_ch = replay["chapter"] if args.chapter is None else args.chapter
        if last_ch < first_ch or last_ch > replay["chapter"]:
            raise ValueError(f"章号必须在已提交范围 {first_ch}–{replay['chapter']} 内")
        results = []
        for ch in range(first_ch, last_ch + 1):
            body_path = ledger.chapter_file(root, ch)
            body = body_path.read_text(encoding="utf-8")
            try:
                item = review_chapter(ch, body)
            except Exception as exc:
                item = {"chapter": ch, "status": "NOT_EVALUATED",
                        "reason": str(exc)[:1200], "score": None}
            item["body_sha256"] = sha(body)
            results.append(item)
        evaluated = [x for x in results if x["status"] == "EVALUATED"]
        report = {"schema": "novelscore-story-review-v1", "version": VERSION,
            "mode": "BLIND_PLUS_ADVERSARIAL", "project": root.name,
            "ulf_verified": True, "range": [first_ch, last_ch],
            "summary": {"evaluated": len(evaluated),
                        "not_evaluated": len(results)-len(evaluated),
                        "mean_score": round(sum(x["score"] for x in evaluated)/len(evaluated),1) if evaluated else None},
            "chapters": results,
            "integrity": "每章正文 SHA256；正文变化后旧报告自动失效，必须重评",
            "boundary": "本报告是模型辅助的章节语义评审，不是客观真理；必须结合原文证据与人工判断。未调用成功的章节明确 NOT_EVALUATED，不伪造分数。"}
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
        print(f"STORY_SCORE_REPORT｜{out}")
        print(f"STORY_SCORE｜已评 {len(evaluated)}｜未评 {len(results)-len(evaluated)}｜均分 {report['summary']['mean_score']}")
        return 0 if evaluated and len(evaluated)==len(results) else 2
    except Exception as exc:
        print(f"STORY_SCORE_BLOCK｜{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
