from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import cv2
from PIL import Image


@dataclass(frozen=True)
class VideoInfo:
    width: int
    height: int
    fps: float
    frame_count: int
    duration_seconds: float


def load_image_thumbnail(path: Path, max_size: tuple[int, int] = (320, 320)) -> Image.Image:
    image = Image.open(path)
    image = image.convert("RGB")
    image.thumbnail(max_size, Image.Resampling.LANCZOS)
    return image


def extract_video_info(
    path: Path,
    capture_factory: Callable[[str], object] | None = None,
) -> VideoInfo:
    factory = capture_factory or cv2.VideoCapture
    capture = factory(str(path))
    if capture is None or not capture.isOpened():
        raise ValueError(f"Unable to open video: {path}")

    try:
        width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        fps = float(capture.get(cv2.CAP_PROP_FPS) or 0.0)
        frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        duration_seconds = frame_count / fps if fps > 0 else 0.0
        return VideoInfo(
            width=width,
            height=height,
            fps=fps,
            frame_count=frame_count,
            duration_seconds=duration_seconds,
        )
    finally:
        release = getattr(capture, "release", None)
        if callable(release):
            release()

