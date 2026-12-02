import json
import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from machine_signal import (
    measure_chapter,
    normalize_text,
    split_sentences,
    run,
    split_paragraphs,
)


class MachineSignalTests(unittest.TestCase):
    def test_deterministic_measurement_has_no_quality_score(self):
        body = (
            "他把回单放在桌面上。对方没有马上回答。\n\n"
            "手机亮起，短信显示款项已经到账。她重新核对了日期。"
        )
        first = measure_chapter(body, "ch1", "ch1.txt", "utf-8", "blank", "abc")
        second = measure_chapter(body, "ch1", "ch1.txt", "utf-8", "blank", "abc")
        self.assertEqual(first, second)
        self.assertNotIn("score", first)
        self.assertNotIn("verdict", first)
        self.assertGreater(first["metrics"]["nonspace_chars"], 0)
        self.assertGreater(first["metrics"]["cjk_chars"], 0)
        self.assertGreaterEqual(first["metrics"]["quoted_text_share"], 0)

    def test_topic_words_are_not_required(self):
        body = "回单压在文件夹下面。\n\n短信来了，款项到账。双方重新核对日期。"
        result = measure_chapter(body, "urban", "urban.txt", "utf-8", "blank", "abc")
        metrics = result["metrics"]
        self.assertGreater(metrics["sentence_count"], 0)
        self.assertGreater(metrics["paragraph_count"], 0)
        self.assertIn("sentence_length", metrics)
        self.assertNotIn("conflict", metrics)
        self.assertNotIn("emotion", metrics)
        self.assertNotIn("payoff", metrics)

    def test_paragraph_mode_is_explicit(self):
        body = "第一行内容。\n第二行内容。\n\n第三行内容。"
        blank = split_paragraphs(body, "blank")
        line = split_paragraphs(body, "line")
        self.assertEqual(len(blank), 2)
        self.assertEqual(len(line), 3)

    def test_sentence_split_keeps_closing_quote_attached(self):
        sentences = split_sentences("她看见短信：“款项已经到账。”随后关掉屏幕。")
        self.assertEqual(sentences, ["她看见短信：“款项已经到账。”", "随后关掉屏幕。"])

    def test_quote_share_is_not_labeled_dialogue(self):
        body = "她看见短信：“款项已经到账。”随后关掉屏幕。"
        result = measure_chapter(body, "quote", "quote.txt", "utf-8", "blank", "abc")
        self.assertEqual(result["metrics"]["quoted_span_count"], 1)
        self.assertGreater(result["metrics"]["quoted_text_share"], 0)
        self.assertNotIn("dialogue_share", result["metrics"])

    def test_position_profile_sentence_counts_partition_chapter(self):
        body = "第一句。中间有“短信到了。”继续写。末尾收束。"
        result = measure_chapter(body, "profile", "profile.txt", "utf-8", "blank", "abc")
        profile = result["metrics"]["position_profile"]
        total = sum(profile[key]["sentence_count"] for key in ("front", "middle", "back"))
        self.assertEqual(total, result["metrics"]["sentence_count"])

    def test_unmatched_quotes_create_limitation_not_penalty(self):
        body = "她打开短信：“款项已经到账。"
        result = measure_chapter(body, "quote", "quote.txt", "utf-8", "blank", "abc")
        self.assertGreater(result["metrics"]["unmatched_quote_count"], 0)
        self.assertTrue(any("未配对引号" in item for item in result["limitations"]))
        self.assertNotIn("score", result)

    def test_file_input_splits_chapters_and_never_changes_source(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "novel.txt"
            original = (
                "第1章 回单\n第一章正文。\n\n第二段。\n"
                "第2章 到账\n第二章正文。\n\n结尾。"
            ).encode("utf-8")
            source.write_bytes(original)
            output = root / "out"
            report = run(source, output, "blank")
            self.assertEqual(report["chapter_count"], 2)
            self.assertEqual(source.read_bytes(), original)
            self.assertTrue((output / "cycle_report.md").exists())
            self.assertTrue((output / "chapters" / "chapter_0001.json").exists())
            payload = json.loads((output / "cycle_report.json").read_text(encoding="utf-8"))
            self.assertFalse(payload["interpretation"]["has_quality_score"])
            self.assertFalse(payload["interpretation"]["writes_to_source"])

    def test_directory_input_natural_order_and_source_read_only(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source_dir = root / "chapters"
            source_dir.mkdir()
            chapter10 = source_dir / "第10章.txt"
            chapter2 = source_dir / "第2章.txt"
            chapter10.write_text("第10章 标题\n第十章内容。", encoding="utf-8")
            chapter2.write_text("第2章 标题\n第二章内容。", encoding="utf-8")
            before = {p.name: p.read_bytes() for p in source_dir.glob("*.txt")}
            report = run(source_dir, root / "reports", "line")
            self.assertEqual(report["chapter_count"], 2)
            self.assertEqual(before, {p.name: p.read_bytes() for p in source_dir.glob("*.txt")})
            names = [item["source_name"] for item in report["chapters"]]
            self.assertEqual(names, ["第2章.txt", "第10章.txt"])
            self.assertEqual(report["chapters"][0]["metrics"]["cjk_chars"], len("第二章内容"))

    def test_short_or_unpunctuated_text_is_flagged_not_scored(self):
        body = normalize_text("短信到了")
        result = measure_chapter(body, "short", "short.txt", "utf-8", "blank", "abc")
        self.assertTrue(result["limitations"])
        self.assertNotIn("score", result)
        self.assertEqual(result["metrics"]["sentence_length"]["iqr"], 0.0)

    def test_rolling_prior_reference_waits_for_five_chapters(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source_dir = root / "chapters"
            source_dir.mkdir()
            for index in range(1, 7):
                body = ("正文内容。" * index) + "\n\n" + ("另一段内容。" * index)
                (source_dir / f"第{index}章.txt").write_text(body, encoding="utf-8")
            report = run(source_dir, root / "reports", "blank")
            first = report["chapters"][0]["relative_to_prior"]
            sixth = report["chapters"][5]["relative_to_prior"]
            self.assertEqual(first["status"], "insufficient_prior")
            self.assertEqual(sixth["status"], "ready")
            self.assertEqual(sixth["prior_n"], 5)
            self.assertIn("nonspace_chars", sixth["fields"])
            self.assertIn("delta_from_prior_median", sixth["fields"]["nonspace_chars"])
            self.assertNotIn("alert", sixth)
            self.assertNotIn("score", sixth)

    def test_output_cannot_be_nested_inside_source_directory(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source_dir = root / "source"
            source_dir.mkdir()
            (source_dir / "one.txt").write_text("正文。", encoding="utf-8")
            with self.assertRaises(ValueError):
                run(source_dir, source_dir / "report", "blank")


if __name__ == "__main__":
    unittest.main()
