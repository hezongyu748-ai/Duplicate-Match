import unittest

from duplicate_finder import build_media_types


class FilterTests(unittest.TestCase):
    def test_build_media_types_maps_checkbox_state_to_media_types(self) -> None:
        self.assertEqual(build_media_types(images=True, videos=False), {"images"})
        self.assertEqual(build_media_types(images=False, videos=True), {"videos"})
        self.assertEqual(build_media_types(images=True, videos=True), {"images", "videos"})
        self.assertEqual(
            build_media_types(images=True, videos=True, documents=True),
            {"images", "videos", "documents"},
        )
