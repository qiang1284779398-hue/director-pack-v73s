#!/usr/bin/env python3
from pathlib import Path
import shutil, zipfile

ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "full-source"
OVERLAY = ROOT / "v8.9.21-overlay"
OUT = ROOT / "build" / "full-package"

def main():
    archives = sorted(SRC_DIR.glob("*.zip"))
    if len(archives) != 1:
        raise SystemExit(f"full-source/ 必须且只能放一个完整导演包 ZIP；当前 {len(archives)} 个")
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    with zipfile.ZipFile(archives[0]) as z:
        z.extractall(OUT)
    candidates = [p for p in OUT.rglob("tools/novelctl.py") if (p.parent / "ledger.py").exists()]
    if len(candidates) != 1:
        raise SystemExit(f"无法唯一定位完整包 tools/novelctl.py；候选数={len(candidates)}")
    pkg = candidates[0].parent.parent
    tools = pkg / "tools"
    shutil.copy2(OVERLAY / "tools/novel_score_story.py", tools / "novel_score_story.py")
    shutil.copy2(OVERLAY / "tools/test_novel_score_story.py", tools / "test_novel_score_story.py")
    ctl = tools / "novelctl.py"
    text = ctl.read_text(encoding="utf-8")
    if "def cmd_story_score(args):" not in text:
        anchor = "def cmd_plan_score(args):"
        if anchor in text:
            pos = text.index(anchor)
            end = text.index("\n\ndef ", pos + len(anchor))
        else:
            anchor = "def cmd_quality(args):"
            pos = text.index(anchor)
            end = text.index("\n\ndef ", pos + len(anchor))
        text = text[:end] + '\n\n\ndef cmd_story_score(args):\n    # Blind + adversarial semantic review of committed chapter prose.\n    return run_tool("novel_score_story.py", *args)' + text[end:]
    if '"story-score": cmd_story_score' not in text:
        key = '"quality": cmd_quality'
        if key not in text:
            raise SystemExit("novelctl 命令表结构与预期不同；停止自动改写")
        text = text.replace(key, key + ', "story-score": cmd_story_score', 1)
    ctl.write_text(text, encoding="utf-8")
    note = pkg / "升级说明" / "升级说明_v8.9.21.md"
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_text("""# v8.9.21｜章节剧情盲审评分集成

本版在完整原包上集成 NovelScore Story Review；保留原有规则、账本、启动入口、quality（ULF结构证据诊断）和 plan-score（结构化计划评分）。新增 story-score 命令，不替代发布门禁，也不修改正文或账本。

## 使用
在项目目录之外准备报告路径，然后运行：

    python tools/novelctl.py story-score --project <项目目录> --json <项目目录外的报告路径>

单章：追加 --chapter N。每章进行盲审与反方复核两次模型调用；需设置 NOVELSCORE_BASE_URL、NOVELSCORE_API_KEY、NOVELSCORE_MODEL。未配置或调用失败的章节标记为 NOT_EVALUATED，不伪造分数。报告含正文 SHA256，正文变化后须重评。

评分是模型辅助诊断，不是客观真理；不能把分数当作自动发布门槛。
""", encoding="utf-8")
    print(f"INTEGRATED_PACKAGE={pkg}")
    print("INTEGRATION_OK")
if __name__ == "__main__":
    main()
