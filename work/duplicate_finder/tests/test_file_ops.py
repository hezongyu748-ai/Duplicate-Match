import tempfile
import unittest
from pathlib import Path

from file_ops import move_to_recycle_bin, prune_groups_after_removal


class FileOpsTests(unittest.TestCase):
    def test_move_to_recycle_bin_delegates_to_injected_handler(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            target = Path(tmp_dir) / "demo.jpg"
            target.write_bytes(b"data")
            calls: list[Path] = []

            move_to_recycle_bin(target, delete_impl=lambda path: calls.append(path))

            self.assertEqual(calls, [target])

    def test_prune_groups_after_removal_removes_file_and_updates_keep_choice(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            keep = root / "keep.jpg"
            removed = root / "drop.jpg"
            third = root / "third.jpg"

            groups = [[keep, removed, third], [root / "x.jpg", root / "y.jpg"]]
            keep_choices = {0: removed, 1: root / "y.jpg"}

            updated_groups, updated_keep_choices, group_removed = prune_groups_after_removal(
                groups,
                keep_choices,
                0,
                removed,
            )

            self.assertFalse(group_removed)
            self.assertEqual(updated_groups[0], [keep, third])
            self.assertEqual(updated_keep_choices[0], keep)
            self.assertEqual(updated_keep_choices[1], root / "y.jpg")

    def test_prune_groups_after_removal_deletes_group_when_only_one_file_left(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            keep = root / "keep.jpg"
            removed = root / "drop.jpg"

            groups = [[keep, removed], [root / "x.jpg", root / "y.jpg"]]
            keep_choices = {0: removed, 1: root / "y.jpg"}

            updated_groups, updated_keep_choices, group_removed = prune_groups_after_removal(
                groups,
                keep_choices,
                0,
                removed,
            )

            self.assertTrue(group_removed)
            self.assertEqual(len(updated_groups), 1)
            self.assertEqual(updated_groups[0], [root / "x.jpg", root / "y.jpg"])
            self.assertEqual(updated_keep_choices, {0: root / "y.jpg"})
