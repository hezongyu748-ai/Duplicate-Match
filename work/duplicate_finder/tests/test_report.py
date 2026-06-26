import unittest
import tempfile
from pathlib import Path

from report import render_report


class ReportTests(unittest.TestCase):
    def test_render_report_includes_group_summary(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            report = render_report(
                duplicate_groups=[[tmp_path / "a.txt", tmp_path / "b.txt"]],
                scanned_roots=[tmp_path],
                language="en",
            )

            self.assertIn("Duplicate Match Report", report)
            self.assertIn("a.txt", report)
            self.assertIn("b.txt", report)
            self.assertIn("2 files", report)

    def test_render_report_marks_kept_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            keep = root / "keep.jpg"
            drop = root / "drop.jpg"
            report = render_report(
                duplicate_groups=[[keep, drop]],
                scanned_roots=[root],
                keep_choices={0: keep},
                language="en",
            )

            self.assertIn("Keep", report)
            self.assertIn("keep.jpg", report)

    def test_render_report_in_chinese(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            keep = root / "keep.jpg"
            drop = root / "drop.jpg"
            report = render_report(
                duplicate_groups=[[keep, drop]],
                scanned_roots=[root],
                keep_choices={0: keep},
                language="zh",
            )

            self.assertIn("重复匹配报告", report)
            self.assertIn("保留", report)
