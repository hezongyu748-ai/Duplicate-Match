from __future__ import annotations

import hashlib
import os
from collections import defaultdict
from pathlib import Path
from typing import Callable, Iterable

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".heic"}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".avi", ".mkv", ".wmv", ".m4v"}
DOCUMENT_EXTENSIONS = {".pdf", ".docx"}


def build_media_types(*, images: bool, videos: bool, documents: bool = False) -> set[str]:
    media_types: set[str] = set()
    if images:
        media_types.add("images")
    if videos:
        media_types.add("videos")
    if documents:
        media_types.add("documents")
    return media_types


def _allowed_extensions(media_types: set[str]) -> set[str]:
    allowed_extensions: set[str] = set()
    if "images" in media_types:
        allowed_extensions |= IMAGE_EXTENSIONS
    if "videos" in media_types:
        allowed_extensions |= VIDEO_EXTENSIONS
    if "documents" in media_types:
        allowed_extensions |= DOCUMENT_EXTENSIONS
    return allowed_extensions


def _iter_media_files(
    roots: Iterable[Path],
    allowed_extensions: set[str],
    min_size_bytes: int,
) -> Iterable[Path]:
    for root in roots:
        if not root.exists():
            continue

        if root.is_file():
            if root.suffix.lower() in allowed_extensions:
                try:
                    if root.stat().st_size >= min_size_bytes:
                        yield root
                except OSError:
                    continue
            continue

        for dirpath, _, filenames in os.walk(root):
            current_dir = Path(dirpath)
            for filename in filenames:
                candidate = current_dir / filename
                if candidate.suffix.lower() not in allowed_extensions:
                    continue
                try:
                    if candidate.stat().st_size >= min_size_bytes:
                        yield candidate
                except OSError:
                    continue


def _hash_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def scan_duplicates(
    roots: list[Path],
    media_types: set[str],
    min_size_bytes: int = 0,
    progress_callback: Callable[[int, int, str], None] | None = None,
) -> list[list[Path]]:
    allowed_extensions = _allowed_extensions(media_types)
    if not allowed_extensions:
        return []

    candidates = list(_iter_media_files(roots, allowed_extensions, min_size_bytes))

    size_buckets: dict[int, list[Path]] = defaultdict(list)
    for path in candidates:
        try:
            size_buckets[path.stat().st_size].append(path)
        except OSError:
            continue

    duplicate_groups: list[list[Path]] = []
    total_candidates = len(candidates)
    hashed_count = 0
    if progress_callback is not None:
        progress_callback(0, total_candidates, "hashing")

    for candidates in size_buckets.values():
        if len(candidates) < 2:
            continue

        hash_buckets: dict[str, list[Path]] = defaultdict(list)
        for path in candidates:
            try:
                hash_buckets[_hash_file(path)].append(path)
            except OSError:
                continue
            hashed_count += 1
            if progress_callback is not None:
                progress_callback(hashed_count, total_candidates, "hashing")

        for group in hash_buckets.values():
            if len(group) > 1:
                duplicate_groups.append(sorted(group))

    if progress_callback is not None and total_candidates == 0:
        progress_callback(0, 0, "hashing")

    duplicate_groups.sort(key=lambda group: (len(group), str(group[0])))
    return duplicate_groups
