import tempfile
import unittest
from pathlib import Path

import cv2
from PIL import Image

from media_preview import extract_video_info, load_image_thumbnail


class PreviewTests(unittest.TestCase):
    def test_load_image_thumbnail_resizes_image(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            image_path = Path(tmp_dir) / "sample.png"
            Image.new("RGB", (1600, 900), color="red").save(image_path)

            thumbnail = load_image_thumbnail(image_path, max_size=(240, 240))

            self.assertLessEqual(thumbnail.width, 240)
            self.assertLessEqual(thumbnail.height, 240)

    def test_extract_video_info_uses_capture_factory(self) -> None:
        class FakeCapture:
            def __init__(self) -> None:
                self.released = False

            def isOpened(self) -> bool:
                return True

            def get(self, prop: int) -> float:
                if prop == cv2.CAP_PROP_FRAME_WIDTH:
                    return 1920
                if prop == cv2.CAP_PROP_FRAME_HEIGHT:
                    return 1080
                if prop == cv2.CAP_PROP_FPS:
                    return 30.0
                if prop == cv2.CAP_PROP_FRAME_COUNT:
                    return 300.0
                return 0.0

            def release(self) -> None:
                self.released = True

        info = extract_video_info(Path("demo.mp4"), capture_factory=lambda _: FakeCapture())

        self.assertEqual(info.width, 1920)
        self.assertEqual(info.height, 1080)
        self.assertEqual(round(info.duration_seconds, 1), 10.0)
