"""Human report localization must never change a diagnostic or gate."""

import json
import re
from string import Formatter
from unittest import TestCase

from diffwisp.demo import demo
from diffwisp.messages import MESSAGES
from diffwisp.render import render
from diffwisp.rules import builtin_rules
from diffwisp.zh import GUIDANCE, localize


class TranslationTests(TestCase):
    def test_every_rule_has_a_title_fix_and_acceptance(self):
        self.assertEqual(set(GUIDANCE), set(builtin_rules()))
        for fields in GUIDANCE.values():
            self.assertEqual(len(fields), 3)
            self.assertTrue(all(fields))

    def test_every_translation_preserves_evidence_slots(self):
        def slots(template):
            return sorted(
                field for _, field, _, _ in Formatter().parse(template) if field is not None
            )

        for name, (en, zh) in MESSAGES.items():
            with self.subTest(name=name):
                self.assertEqual(slots(en), slots(zh))

    def test_zh_prompt_is_confirmed_and_fully_localized(self):
        report = demo()
        prompt = render(report, "prompt", language="zh")
        self.assertIn("验收条件", prompt)
        self.assertNotIn("reserve_stock", prompt)
        self.assertNotIn("src/storage.py", prompt)
        for item in report.introduced(True):
            zh = localize(item)
            for field in (zh.title, zh.evidence, zh.fix, zh.acceptance):
                self.assertIn(field, prompt)

    def test_machine_formats_remain_language_independent(self):
        report = demo()
        for fmt in ("json", "sarif"):
            self.assertEqual(render(report, fmt, language="zh"), render(report, fmt))
        for fmt in ("text", "markdown", "github"):
            content = render(report, fmt, language="zh")
            self.assertIn("异常被静默忽略", content)
            self.assertIn("TimeoutError", content)

    def test_html_embeds_the_same_localized_exports(self):
        report = demo()
        page = render(report, "html", language="zh")
        data = json.loads(
            re.search(r'<script id="payload" type="application/json">(.+?)</script>', page, re.S)[1]
        )
        self.assertEqual(data["language"], "zh")
        self.assertEqual(data["zh"]["summary"], render(report, "github", language="zh"))
        self.assertEqual(data["zh"]["markdown"], render(report, "markdown", language="zh"))
        for lang in (data, data["zh"]):
            for f, text in zip(report.findings, lang["tasks"], strict=True):
                self.assertEqual(bool(text), f.status == "new" and f.confirmed)
