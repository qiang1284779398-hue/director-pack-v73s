#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""novelctl — unified director-pack launcher."""
import json
import subprocess
import sys
from pathlib import Path

PKG = Path(__file__).resolve().parent.parent
TOOLS = PKG / "tools"
DELTA_CAP = 2000


def run_tool(script, *args):
    r = subprocess.run([sys.executable, str(TOOLS / script), *args], capture_output=True, text=True)
    sys.stdout.write(r.stdout)
    if r.stderr:
        sys.stderr.write(r.stderr)
    return r.returncode


def load_manifest():
    return json.loads((PKG / "规则清单.json").read_text(encoding="utf-8"))


def cmd_find(args):
    return run_tool("rulefind.py", *args)


def cmd_draft(args):
    return run_tool("draft_events.py", *args)


def cmd_load(args):
    if not args:
        print("用法: novelctl.py load <条目id>")
        return 2
    rc = run_tool("rulefind.py", "--show", args[0])
    print("—— 关联（必须/条件同读见下） ——")
    return rc or run_tool("rulefind.py", "--related", args[0])


def cmd_applicable(args):
    tags = []
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--tags" and i + 1 < len(args):
            tags += args[i + 1].split(","); i += 2
        elif a.startswith("--tags="):
            tags += a.split("=", 1)[1].split(","); i += 1
        elif not a.startswith("--"):
            tags += a.split(","); i += 1
        else:
            i += 1
    tags = [t.strip() for t in tags if t.strip()]
    if not tags:
        print("用法: novelctl.py applicable 观察,移动,获知")
        return 2
    tagmap = json.loads((PKG / "触发标签.json").read_text(encoding="utf-8"))["tags"]
    man = {e["id"]: e for e in load_manifest()["entries"]}
    hits = []
    for eid, etags in tagmap.items():
        inter = [t for t in etags if t in tags]
        if inter and eid in man:
            hits.append((len(inter), eid, inter))
    hits.sort(key=lambda x: (-x[0], x[1]))
    print(f"本章标签 {tags} → 适用集 {len(hits)} 条（按命中标签数排序；仍须逐条 load 读原文）：")
    for n, eid, inter in hits:
        e = man[eid]
        print(f"- {e['name']}（{eid}）｜阶段 {e.get('stage', '')}｜命中 {inter}｜{e['file']} §{e.get('section', '')}")
    base = [eid for eid, etags in tagmap.items() if "每章" in etags and eid in man]
    print(f"另：常驻每章条目 {len(base)} 条不在上列，按原流程每章执行。")
    return 0


def delta_dir(project):
    return Path(project) / "handoff" / "状态增量"


def cmd_update(args):
    project = chapter = payload = None
    i = 0
    while i < len(args):
        if args[i] == "--project":
            project = args[i + 1]; i += 2
        elif args[i] == "--chapter":
            chapter = int(args[i + 1]); i += 2
        elif args[i] == "--json":
            payload = args[i + 1]; i += 2
        elif args[i] == "--file":
            payload = Path(args[i + 1]).read_text(encoding="utf-8"); i += 2
        else:
            i += 1
    if not project or chapter is None or payload is None:
        print("用法: novelctl.py update --project <项目目录> --chapter N --json '<JSON对象>'")
        return 2
    try:
        data = json.loads(payload)
    except json.JSONDecodeError as e:
        print(f"JSON 解析失败，未写入：{e}")
        return 1
    d = delta_dir(project); d.mkdir(parents=True, exist_ok=True)
    f = d / f"ch{chapter:04d}.json"
    f.write_text(json.dumps({"chapter": chapter, **data}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"状态增量已存：{f}（{f.stat().st_size} 字节）。缓存非真值源。")
    return 0


def read_deltas(project):
    d = delta_dir(project)
    if not d.is_dir():
        return ""
    out, total = [], 0
    for f in sorted(d.glob("ch*.json")):
        t = f.read_text(encoding="utf-8").strip()
        if total + len(t) > DELTA_CAP:
            out.append(f"（增量过多已截断，其余见 {d}）"); break
        out.append(f"[{f.stem}] {t}"); total += len(t)
    return "\n".join(out)


def cmd_next(args):
    project = None; rest = []; i = 0
    while i < len(args):
        if args[i] == "--project":
            project = args[i + 1]; i += 2
        else:
            rest.append(args[i]); i += 1
    if not project:
        print("用法: novelctl.py next --project <项目目录>")
        return 2
    rc = run_tool("contextpack.py", "--root", project, *rest)
    deltas = read_deltas(project)
    if deltas:
        print("\n## 状态增量（缓存非真值源）\n"); print(deltas)
    return rc


def cmd_quality(args):
    return run_tool("novel_score_x.py", *args)


def cmd_plan_score(args):
    return run_tool("novel_score_plan.py", *args)


def cmd_start(args):
    project = None
    for i, a in enumerate(args):
        if a == "--project" and i + 1 < len(args):
            project = args[i + 1]
    print("启动三件套：AGENT.md → 操作说明_极速执行.md → 索引/规则总索引.md（不整读规则库）")
    rc = run_tool("rulefind.py", "--check")
    if project:
        print("\n—— 当前项目上下文包 ——")
        return rc or cmd_next(["--project", project])
    return rc


def main():
    if len(sys.argv) < 2:
        print(__doc__); return 0
    cmd, rest = sys.argv[1], sys.argv[2:]
    table = {"find": cmd_find, "load": cmd_load, "applicable": cmd_applicable,
             "update": cmd_update, "next": cmd_next, "start": cmd_start,
             "draft": cmd_draft, "quality": cmd_quality, "plan-score": cmd_plan_score}
    if cmd not in table:
        print(f"未知命令 {cmd}；可用：{sorted(table)}"); return 2
    return table[cmd](rest)


if __name__ == "__main__":
    sys.exit(main())
