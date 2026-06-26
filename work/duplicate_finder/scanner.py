from __future__ import annotations

import hashlib
import os
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".heic"}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".avi", ".mkv", ".wmv", ".m4v"}
DOCUMENT_EXTENSIONS = {".pdf", ".docx"}


@dataclass(frozen=True)
class CandidateFile:
    path: Path
    size: int
    root_index: int | None


@dataclass(frozen=True)
class FileRecord:
    path: Path
    size: int
    file_hash: str
    root_index: int | None


@dataclass(frozen=True)
class FolderMatch:
    left_root: Path
    right_root: Path
    left_folder: Path
    right_folder: Path
    shared_files: int
    left_file_count: int
    right_file_count: int
    left_total_bytes: int
    right_total_bytes: int
    match_ratio: float
    shared_samples: tuple[tuple[Path, Path], ...]
    delete_candidate: Path
    keep_candidate: Path


@dataclass(frozen=True)
class ScanAnalysis:
    duplicate_groups: list[list[Path]]
    folder_matches: list[FolderMatch]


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


def _root_index_for_path(path: Path, roots: list[Path]) -> int | None:
    for index, root in enumerate(roots):
        try:
            path.relative_to(root)
        except ValueError:
            continue
        return index
    return None


def _iter_media_files(
    roots: Iterable[Path],
    allowed_extensions: set[str],
    min_size_bytes: int,
) -> Iterable[CandidateFile]:
    root_list = list(roots)
    for root in root_list:
        if not root.exists():
            continue

        if root.is_file():
            if root.suffix.lower() in allowed_extensions:
                try:
                    size = root.stat().st_size
                except OSError:
                    continue
                if size >= min_size_bytes:
                    yield CandidateFile(path=root, size=size, root_index=_root_index_for_path(root, root_list))
            continue

        for dirpath, _, filenames in os.walk(root):
            current_dir = Path(dirpath)
            for filename in filenames:
                candidate = current_dir / filename
                if candidate.suffix.lower() not in allowed_extensions:
                    continue
                try:
                    size = candidate.stat().st_size
                except OSError:
                    continue
                if size < min_size_bytes:
                    continue
                yield CandidateFile(path=candidate, size=size, root_index=_root_index_for_path(candidate, root_list))


def _hash_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def _scan_file_records(
    roots: list[Path],
    media_types: set[str],
    min_size_bytes: int,
    progress_callback: Callable[[int, int, str], None] | None = None,
) -> tuple[list[FileRecord], list[list[Path]]]:
    allowed_extensions = _allowed_extensions(media_types)
    if not allowed_extensions:
        return [], []

    candidates = list(_iter_media_files(roots, allowed_extensions, min_size_bytes))

    size_buckets: dict[int, list[CandidateFile]] = defaultdict(list)
    for candidate in candidates:
        size_buckets[candidate.size].append(candidate)

    duplicate_groups: list[list[Path]] = []
    file_records: list[FileRecord] = []
    total_candidates = len(candidates)
    hashed_count = 0
    if progress_callback is not None:
        progress_callback(0, total_candidates, "hashing")

    for bucket in size_buckets.values():
        hash_buckets: dict[str, list[CandidateFile]] = defaultdict(list)
        for candidate in bucket:
            try:
                file_hash = _hash_file(candidate.path)
            except OSError:
                continue
            file_records.append(
                FileRecord(
                    path=candidate.path,
                    size=candidate.size,
                    file_hash=file_hash,
                    root_index=candidate.root_index,
                )
            )
            hash_buckets[file_hash].append(candidate)
            hashed_count += 1
            if progress_callback is not None:
                progress_callback(hashed_count, total_candidates, "hashing")

        for group in hash_buckets.values():
            if len(group) > 1:
                duplicate_groups.append(sorted(candidate.path for candidate in group))

    if progress_callback is not None and total_candidates == 0:
        progress_callback(0, 0, "hashing")

    duplicate_groups.sort(key=lambda group: (len(group), str(group[0])))
    return file_records, duplicate_groups


def _folder_stats(
    file_records: list[FileRecord],
    roots: list[Path],
) -> tuple[
    dict[Path, Counter[str]],
    dict[Path, dict[str, Path]],
    dict[Path, int],
    dict[Path, int],
]:
    folder_hash_counts: dict[Path, Counter[str]] = defaultdict(Counter)
    folder_samples: dict[Path, dict[str, Path]] = defaultdict(dict)
    folder_file_counts: dict[Path, int] = defaultdict(int)
    folder_total_bytes: dict[Path, int] = defaultdict(int)

    resolved_roots: list[Path | None] = []
    for root in roots:
        if root.exists() and root.is_dir():
            try:
                resolved_roots.append(root.resolve())
            except OSError:
                resolved_roots.append(None)
        else:
            resolved_roots.append(None)

    for record in file_records:
        if record.root_index is None:
            continue
        root = resolved_roots[record.root_index] if record.root_index < len(resolved_roots) else None
        if root is None:
            continue

        try:
            current = record.path.parent.resolve()
        except OSError:
            continue

        while True:
            if current == current.parent:
                break
            try:
                current.relative_to(root)
            except ValueError:
                break

            folder_hash_counts[current][record.file_hash] += 1
            folder_samples[current].setdefault(record.file_hash, record.path)
            folder_file_counts[current] += 1
            folder_total_bytes[current] += record.size

            if current == root:
                break
            current = current.parent

    return folder_hash_counts, folder_samples, folder_file_counts, folder_total_bytes


def _shared_file_count(left_counts: Counter[str], right_counts: Counter[str]) -> int:
    return sum(min(left_counts[file_hash], right_counts[file_hash]) for file_hash in left_counts.keys() & right_counts.keys())


def _pick_folder_order(
    left_folder: Path,
    right_folder: Path,
    left_file_count: int,
    right_file_count: int,
    left_total_bytes: int,
    right_total_bytes: int,
) -> tuple[Path, Path]:
    left_key = (left_total_bytes, left_file_count, str(left_folder))
    right_key = (right_total_bytes, right_file_count, str(right_folder))
    if left_key <= right_key:
        return left_folder, right_folder
    return right_folder, left_folder


def _build_folder_matches(
    file_records: list[FileRecord],
    roots: list[Path],
    *,
    similarity_threshold: float,
    min_shared_files: int,
) -> list[FolderMatch]:
    folder_hash_counts, folder_samples, folder_file_counts, folder_total_bytes = _folder_stats(file_records, roots)

    if not folder_hash_counts:
        return []

    hash_to_folders: dict[str, list[tuple[Path, int]]] = defaultdict(list)
    for folder, counts in folder_hash_counts.items():
        for file_hash, count in counts.items():
            hash_to_folders[file_hash].append((folder, count))

    shared_pair_counts: dict[tuple[Path, Path], int] = defaultdict(int)
    for entries in hash_to_folders.values():
        if len(entries) < 2:
            continue
        for left_index in range(len(entries) - 1):
            left_folder, left_count = entries[left_index]
            for right_folder, right_count in entries[left_index + 1 :]:
                pair = (left_folder, right_folder) if str(left_folder) <= str(right_folder) else (right_folder, left_folder)
                shared_pair_counts[pair] += min(left_count, right_count)

    root_lookup = [root.resolve() for root in roots if root.exists() and root.is_dir()]
    matches: list[FolderMatch] = []
    seen_pairs: set[tuple[Path, Path]] = set()

    for (left_folder, right_folder), shared_files in shared_pair_counts.items():
        if shared_files < min_shared_files:
            continue

        left_total_files = folder_file_counts[left_folder]
        right_total_files = folder_file_counts[right_folder]
        smaller_total_files = min(left_total_files, right_total_files)
        if smaller_total_files < min_shared_files:
            continue

        match_ratio = shared_files / smaller_total_files if smaller_total_files else 0.0
        if match_ratio < similarity_threshold:
            continue

        left_total_bytes = folder_total_bytes[left_folder]
        right_total_bytes = folder_total_bytes[right_folder]
        delete_candidate, keep_candidate = _pick_folder_order(
            left_folder,
            right_folder,
            left_total_files,
            right_total_files,
            left_total_bytes,
            right_total_bytes,
        )
        ordered_pair = tuple(sorted((left_folder, right_folder), key=str))
        if ordered_pair in seen_pairs:
            continue
        seen_pairs.add(ordered_pair)

        left_root = next(
            (root for root in root_lookup if left_folder == root or left_folder.is_relative_to(root)),
            left_folder.parent,
        )
        right_root = next(
            (root for root in root_lookup if right_folder == root or right_folder.is_relative_to(root)),
            right_folder.parent,
        )

        shared_hashes = sorted(folder_hash_counts[left_folder].keys() & folder_hash_counts[right_folder].keys())
        shared_samples: list[tuple[Path, Path]] = []
        for file_hash in shared_hashes[:10]:
            left_sample = folder_samples[left_folder].get(file_hash)
            right_sample = folder_samples[right_folder].get(file_hash)
            if left_sample is None or right_sample is None:
                continue
            shared_samples.append((left_sample, right_sample))

        matches.append(
            FolderMatch(
                left_root=left_root,
                right_root=right_root,
                left_folder=left_folder,
                right_folder=right_folder,
                shared_files=shared_files,
                left_file_count=left_total_files,
                right_file_count=right_total_files,
                left_total_bytes=left_total_bytes,
                right_total_bytes=right_total_bytes,
                match_ratio=match_ratio,
                shared_samples=tuple(shared_samples),
                delete_candidate=delete_candidate,
                keep_candidate=keep_candidate,
            )
        )

    matches.sort(
        key=lambda match: (
            -match.match_ratio,
            -match.shared_files,
            min(match.left_total_bytes, match.right_total_bytes),
            str(match.delete_candidate),
            str(match.keep_candidate),
        )
    )
    return matches


def scan_duplicates(
    roots: list[Path],
    media_types: set[str],
    min_size_bytes: int = 0,
    progress_callback: Callable[[int, int, str], None] | None = None,
) -> list[list[Path]]:
    _, duplicate_groups = _scan_file_records(roots, media_types, min_size_bytes, progress_callback)
    return duplicate_groups


def scan_folder_matches(
    roots: list[Path],
    media_types: set[str],
    min_size_bytes: int = 0,
    similarity_threshold: float = 0.8,
    min_shared_files: int = 3,
    progress_callback: Callable[[int, int, str], None] | None = None,
) -> list[FolderMatch]:
    file_records, _ = _scan_file_records(roots, media_types, min_size_bytes, progress_callback)
    return _build_folder_matches(
        file_records,
        roots,
        similarity_threshold=similarity_threshold,
        min_shared_files=min_shared_files,
    )


def analyze_scan(
    roots: list[Path],
    media_types: set[str],
    min_size_bytes: int = 0,
    similarity_threshold: float = 0.8,
    min_shared_files: int = 3,
    progress_callback: Callable[[int, int, str], None] | None = None,
) -> ScanAnalysis:
    file_records, duplicate_groups = _scan_file_records(roots, media_types, min_size_bytes, progress_callback)
    folder_matches = _build_folder_matches(
        file_records,
        roots,
        similarity_threshold=similarity_threshold,
        min_shared_files=min_shared_files,
    )
    return ScanAnalysis(duplicate_groups=duplicate_groups, folder_matches=folder_matches)
