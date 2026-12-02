#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline unit tests for NovelScore Story Review validators."""
import unittest
import novel_score_story as ns


def sample():
    quote = "他推开门，屋里没有灯。"
    return {"dimensions": {
        key: {"score": 7, "evidence": [quote], "reason": "动作具体，形成了可验证的现场信息"}
        for key, _, _ in ns.DIMENSIONS
    }, "strengths": ["动作清楚"], "weaknesses": ["冲突压力仍可加强"],
        "revision_actions": ["让阻力在本章内产生实际后果"]}


class StoryReviewTests(unittest.TestCase):
    def test_exact_evidence_and_ten_dimensions(self):
        body = "他推开门，屋里没有灯。随后他停住脚步。"
        result = ns.validate_review(sample(), body, "blind")
        self.assertEqual(len(result["dimensions"]), 10)
        self.assertEqual(result["score"], 70.0)

    def test_rejects_fabricated_quote(self):
        obj = sample()
        obj["dimensions"]["conflict"]["evidence"] = ["正文中不存在的证据"]
        with self.assertRaises(ValueError):
            ns.validate_review(obj, "他推开门，屋里没有灯。", "blind")

    def test_rejects_missing_dimension(self):
        obj = sample()
        del obj["dimensions"]["payoff"]
        with self.assertRaises(ValueError):
            ns.validate_review(obj, "他推开门，屋里没有灯。", "blind")

    def test_hash_changes_when_body_changes(self):
        self.assertNotEqual(ns.sha("第一版正文"), ns.sha("第二版正文"))

    def test_json_extraction_from_fence(self):
        obj = sample()
        parsed = ns._extract_json("```json\n" + __import__("json").dumps(obj, ensure_ascii=False) + "\n```")
        self.assertEqual(set(parsed["dimensions"]), ns.DIMENSION_KEYS)


if __name__ == "__main__":
    unittest.main()
