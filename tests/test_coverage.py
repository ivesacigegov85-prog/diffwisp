from diffwisp.coverage import read_coverage
from diffwisp.model import ReviewError

from .support import Sandbox


class CoverageReaders(Sandbox):
    def test_report_formats(self):
        for data in [
            '{"totals":{"num_statements":3,"covered_lines":2,"percent_covered":80}}',
            '{"total":{"lines":{"total":3,"covered":2}}}',
            "SF:a.py\nDA:1,1\nDA:2,1\nDA:3,0\nend_of_record\n",
            '<coverage lines-valid="3" lines-covered="2" line-rate=".1"/>',
            '<coverage line-rate="0.66666667"/>',
        ]:
            with self.subTest(data=data):
                self.assertEqual(read_coverage(self.put("file", data)), 66.67)

    def test_lcov_repeat_test_merge(self):
        data = "SF:a\nDA:1,1\nDA:2,0\nend_of_record\nSF:a\nDA:1,0\nDA:2,1\nend_of_record\n"
        self.assertEqual(read_coverage(self.put("coverage.info", data)), 100)

    def test_no_coverage_different_from_zero(self):
        self.assertIsNone(read_coverage(None))
        self.assertIsNone(
            read_coverage(self.put("coverage", '<coverage lines-valid="0" lines-covered="0"/>'))
        )
        self.assertEqual(read_coverage(self.put("coverage", '<coverage line-rate="0"/>')), 0)

    def test_reject_invalid_coverage(self):
        for invalid in [
            "",
            "N/A",
            "SF:a\nDA:0,2",
            "SF:a\nDA:8,-1",
            "SF:a\nend_of_record\nDA:8,1",
            "{}",
            "<notcoverage/>",
            '<coverage line-rate="nan"/>',
            '{"totals":{"num_statements":1,"covered_lines":2}}',
            '<!DOCTYPE x><coverage line-rate="1"/>',
            '{"total":{"lines":{"total":-1}}}',
        ]:
            with self.subTest(invalid=invalid), self.assertRaises(ReviewError):
                read_coverage(self.put("report", invalid))
