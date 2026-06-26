import tempfile
import unittest
from pathlib import Path

from duplicate_finder import analyze_scan, scan_duplicates


class ScannerTests(unittest.TestCase):
    def test_scan_duplicates_filters_to_images_and_videos_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            (root / "img1.jpg").write_bytes(b"same-bytes")
            (root / "img2.png").write_bytes(b"same-bytes")
            (root / "movie1.mp4").write_bytes(b"same-bytes")
            (root / "note.txt").write_bytes(b"same-bytes")

            groups = scan_duplicates([root], media_types={"images", "videos"})

            names = sorted(path.name for group in groups for path in group)
            self.assertEqual(names, ["img1.jpg", "img2.png", "movie1.mp4"])

    def test_scan_duplicates_finds_exact_duplicates_by_content(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            (root / "a" / "one.jpg").parent.mkdir(parents=True)
            (root / "b" / "two.jpg").parent.mkdir(parents=True)
            (root / "a" / "one.jpg").write_bytes(b"same-content")
            (root / "b" / "two.jpg").write_bytes(b"same-content")
            (root / "c" / "three.jpg").parent.mkdir(parents=True)
            (root / "c" / "three.jpg").write_bytes(b"different-content")

            groups = scan_duplicates([root], media_types={"images"})

            self.assertEqual(len(groups), 1)
            self.assertEqual(sorted(path.name for path in groups[0]), ["one.jpg", "two.jpg"])

    def test_scan_duplicates_respects_minimum_size(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            (root / "small-a.jpg").write_bytes(b"small")
            (root / "small-b.jpg").write_bytes(b"small")
            large_payload = b"large" * 200_000
            (root / "large-a.jpg").write_bytes(large_payload)
            (root / "large-b.jpg").write_bytes(large_payload)

            groups = scan_duplicates([root], media_types={"images"}, min_size_bytes=500 * 1024)

            self.assertEqual(len(groups), 1)
            self.assertEqual(sorted(path.name for path in groups[0]), ["large-a.jpg", "large-b.jpg"])

    def test_scan_duplicates_reports_progress(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            (root / "a.jpg").write_bytes(b"same-content")
            (root / "b.jpg").write_bytes(b"same-content")

            events: list[tuple[int, int, str]] = []

            groups = scan_duplicates(
                [root],
                media_types={"images"},
                progress_callback=lambda current, total, stage: events.append((current, total, stage)),
            )

            self.assertEqual(len(groups), 1)
            self.assertTrue(events, "expected progress events")
            self.assertEqual(events[-1][:2], (2, 2))
            self.assertEqual(events[-1][2], "hashing")

    def test_scan_duplicates_accepts_multiple_roots(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root_a = Path(tmp_dir) / "a"
            root_b = Path(tmp_dir) / "b"
            root_a.mkdir()
            root_b.mkdir()
            (root_a / "one.jpg").write_bytes(b"same-content")
            (root_b / "two.jpg").write_bytes(b"same-content")

            groups = scan_duplicates([root_a, root_b], media_types={"images"})

            self.assertEqual(len(groups), 1)
            self.assertEqual(sorted(path.name for path in groups[0]), ["one.jpg", "two.jpg"])

    def test_scan_duplicates_includes_documents(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            (root / "a.pdf").write_bytes(b"same-document")
            (root / "b.docx").write_bytes(b"same-document")
            (root / "c.pdf").write_bytes(b"different-document")

            groups = scan_duplicates([root], media_types={"documents"})

            self.assertEqual(len(groups), 1)
            self.assertEqual(sorted(path.name for path in groups[0]), ["a.pdf", "b.docx"])

    def test_folder_similarity_flags_high_overlap_between_two_roots(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root_a = Path(tmp_dir) / "a"
            root_b = Path(tmp_dir) / "b"
            (root_a / "album").mkdir(parents=True)
            (root_b / "album").mkdir(parents=True)

            shared_payloads = [b"photo-1", b"photo-2", b"photo-3"]
            for index, payload in enumerate(shared_payloads, start=1):
                (root_a / "album" / f"shared-{index}.jpg").write_bytes(payload)
                (root_b / "album" / f"copy-{index}.jpg").write_bytes(payload)

            (root_b / "album" / "only-b.jpg").write_bytes(b"unique")

            result = analyze_scan(
                [root_a, root_b],
                media_types={"images"},
                similarity_threshold=0.8,
                min_shared_files=3,
            )

            self.assertTrue(
                any(
                    {
                        match.left_folder,
                        match.right_folder,
                    }
                    == {root_a / "album", root_b / "album"}
                    and match.shared_files == 3
                    and abs(match.match_ratio - 1.0) < 1e-9
                    for match in result.folder_matches
                ),
                "expected the matching album folders to be flagged",
            )

    def test_folder_similarity_works_with_single_root(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            (root / "one").mkdir()
            (root / "two").mkdir()

            for index in range(3):
                payload = f"photo-{index}".encode("utf-8")
                (root / "one" / f"a-{index}.jpg").write_bytes(payload)
                (root / "two" / f"b-{index}.jpg").write_bytes(payload)

            result = analyze_scan(
                [root],
                media_types={"images"},
                similarity_threshold=0.8,
                min_shared_files=3,
            )

            self.assertTrue(result.folder_matches, "expected folder matches from a single scan root")
