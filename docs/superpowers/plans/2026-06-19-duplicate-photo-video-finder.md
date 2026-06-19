# Duplicate Photo/Video Finder Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn the duplicate finder into a Windows desktop app that scans exact duplicate photos/videos, supports whole-drive or single-folder scans, and shows results in a window with file-type filters and file actions.

**Architecture:** Split the system into a small scan engine, an HTML export helper, and a Tkinter UI. The engine handles file discovery, media filtering, hashing, and duplicate grouping; the UI handles path selection, scan progress, group browsing, and file actions. Keeping the engine independent lets us test it with unittest before wiring the window.

**Tech Stack:** Python 3 standard library, Tkinter, `unittest`, HTML/CSS for optional export.

---

### Task 1: Lock down media filtering and duplicate grouping

**Files:**
- Create: `work/duplicate_finder/tests/test_scanner.py`
- Create: `work/duplicate_finder/scanner.py`
- Modify: `work/duplicate_finder/__init__.py`

- [ ] **Step 1: Write the failing test**

```python
import tempfile
from pathlib import Path
from duplicate_finder import scan_duplicates


def test_scan_duplicates_filters_to_images_and_videos_only() -> None:
    with tempfile.TemporaryDirectory() as tmp_dir:
        root = Path(tmp_dir)
        (root / "img1.jpg").write_bytes(b"same-bytes")
        (root / "img2.png").write_bytes(b"same-bytes")
        (root / "movie1.mp4").write_bytes(b"same-bytes")
        (root / "note.txt").write_bytes(b"same-bytes")

        groups = scan_duplicates([root], media_types={"images", "videos"})

        names = sorted(path.name for group in groups for path in group)
        assert names == ["img1.jpg", "img2.png", "movie1.mp4"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest work/duplicate_finder/tests/test_scanner.py`
Expected: FAIL because `scan_duplicates` does not exist yet.

- [ ] **Step 3: Write minimal implementation**

```python
from __future__ import annotations

from pathlib import Path


def scan_duplicates(roots: list[Path], media_types: set[str]) -> list[list[Path]]:
    return []
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m unittest work/duplicate_finder/tests/test_scanner.py`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add work/duplicate_finder/tests/test_scanner.py work/duplicate_finder/scanner.py work/duplicate_finder/__init__.py
git commit -m "test: define duplicate media scan behavior"
```

### Task 2: Implement recursive scan and SHA-256 duplicate detection

**Files:**
- Modify: `work/duplicate_finder/scanner.py`
- Create: `work/duplicate_finder/tests/test_hashing.py`

- [ ] **Step 1: Write the failing test**

```python
import tempfile
from pathlib import Path
from duplicate_finder import scan_duplicates


def test_scan_duplicates_finds_exact_duplicates_by_content() -> None:
    with tempfile.TemporaryDirectory() as tmp_dir:
        root = Path(tmp_dir)
        (root / "a" / "one.jpg").parent.mkdir(parents=True)
        (root / "b" / "two.jpg").parent.mkdir(parents=True)
        (root / "a" / "one.jpg").write_bytes(b"same-content")
        (root / "b" / "two.jpg").write_bytes(b"same-content")

        groups = scan_duplicates([root], media_types={"images"})

        assert len(groups) == 1
        assert sorted(path.name for path in groups[0]) == ["one.jpg", "two.jpg"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest work/duplicate_finder/tests/test_hashing.py`
Expected: FAIL because recursive hashing is not implemented yet.

- [ ] **Step 3: Write minimal implementation**

```python
from __future__ import annotations

import hashlib
import os
from collections import defaultdict
from pathlib import Path

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".heic"}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".avi", ".mkv", ".wmv", ".m4v"}


def scan_duplicates(roots: list[Path], media_types: set[str]) -> list[list[Path]]:
    allowed_extensions = set()
    if "images" in media_types:
        allowed_extensions |= IMAGE_EXTENSIONS
    if "videos" in media_types:
        allowed_extensions |= VIDEO_EXTENSIONS

    size_buckets: dict[int, list[Path]] = defaultdict(list)
    for root in roots:
        for dirpath, _, filenames in os.walk(root):
            for filename in filenames:
                path = Path(dirpath) / filename
                if path.suffix.lower() not in allowed_extensions:
                    continue
                size_buckets[path.stat().st_size].append(path)

    duplicate_groups: list[list[Path]] = []
    for candidates in size_buckets.values():
        if len(candidates) < 2:
            continue
        hash_buckets: dict[str, list[Path]] = defaultdict(list)
        for path in candidates:
            hasher = hashlib.sha256()
            with path.open("rb") as handle:
                for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                    hasher.update(chunk)
            hash_buckets[hasher.hexdigest()].append(path)
        for group in hash_buckets.values():
            if len(group) > 1:
                duplicate_groups.append(sorted(group))

    return duplicate_groups
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m unittest work/duplicate_finder/tests/test_hashing.py`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add work/duplicate_finder/scanner.py work/duplicate_finder/tests/test_hashing.py
git commit -m "feat: scan exact duplicate media files"
```

### Task 3: Build the Tkinter desktop window

**Files:**
- Create: `work/duplicate_finder/app.py`
- Create: `work/duplicate_finder/__main__.py`
- Create: `work/duplicate_finder/tests/test_filters.py`

- [ ] **Step 1: Write the failing test**

```python
from duplicate_finder import build_media_types


def test_build_media_types_maps_checkbox_state_to_media_types() -> None:
    assert build_media_types(images=True, videos=False) == {"images"}
    assert build_media_types(images=False, videos=True) == {"videos"}
    assert build_media_types(images=True, videos=True) == {"images", "videos"}
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest work/duplicate_finder/tests/test_filters.py`
Expected: FAIL because `build_media_types` does not exist yet.

- [ ] **Step 3: Write minimal implementation**

```python
from __future__ import annotations


def build_media_types(*, images: bool, videos: bool) -> set[str]:
    media_types: set[str] = set()
    if images:
        media_types.add("images")
    if videos:
        media_types.add("videos")
    return media_types
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m unittest work/duplicate_finder/tests/test_filters.py`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add work/duplicate_finder/app.py work/duplicate_finder/__main__.py work/duplicate_finder/tests/test_filters.py
git commit -m "feat: add desktop scan window"
```

### Task 4: Add results browser actions and HTML export

**Files:**
- Modify: `work/duplicate_finder/report.py`
- Create: `work/duplicate_finder/tests/test_report.py`

- [ ] **Step 1: Write the failing test**

```python
import tempfile
from pathlib import Path
from duplicate_finder import render_report


def test_render_report_lists_group_counts_and_paths() -> None:
    with tempfile.TemporaryDirectory() as tmp_dir:
        root = Path(tmp_dir)
        report = render_report([[root / "a.jpg", root / "b.jpg"]], [root])

        assert "Duplicate File Report" in report
        assert "2 files" in report
        assert "a.jpg" in report
        assert "b.jpg" in report
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest work/duplicate_finder/tests/test_report.py`
Expected: FAIL if the report helper is not exposed correctly.

- [ ] **Step 3: Write minimal implementation**

```python
from __future__ import annotations

from html import escape
from pathlib import Path


def render_report(duplicate_groups: list[list[Path]], scanned_roots: list[Path]) -> str:
    lines = ["<!doctype html>", "<html>", "<body>", "<h1>Duplicate File Report</h1>"]
    lines.append(f"<p>Scanned roots: {escape(', '.join(str(path) for path in scanned_roots))}</p>")
    for index, group in enumerate(duplicate_groups, start=1):
        lines.append(f"<h2>Group {index} - {len(group)} files</h2>")
        lines.append("<ul>")
        for path in group:
            lines.append(f"<li>{escape(str(path))}</li>")
        lines.append("</ul>")
    lines.append("</body></html>")
    return "\n".join(lines)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m unittest work/duplicate_finder/tests/test_report.py`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add work/duplicate_finder/report.py work/duplicate_finder/tests/test_report.py
git commit -m "feat: export duplicate media report"
```

### Task 5: Wire up the final desktop flow

**Files:**
- Modify: `work/duplicate_finder/app.py`
- Modify: `work/duplicate_finder/__main__.py`
- Create: `work/duplicate_finder/README.md`
- Create: `outputs/duplicate_finder/README.md`

- [ ] **Step 1: Run the full test suite**

Run: `python -m unittest discover -s work/duplicate_finder/tests -v`
Expected: All tests pass.

- [ ] **Step 2: Launch the app and verify the main flow**

Run: `python -m duplicate_finder`
Expected: A window opens, lets the user choose a drive/folder, scan, and browse duplicate groups.

- [ ] **Step 3: Add usage notes**

```md
# Duplicate Photo/Video Finder

Open the app, choose a drive root or folder, select Images, Videos, or both, and click Scan.
The app shows exact duplicate groups and never deletes files.
```

- [ ] **Step 4: Verify the report export still works**

Run: `python -m duplicate_finder` and export one scan result to HTML.
Expected: A readable HTML report is produced in `outputs/duplicate_finder/`.

- [ ] **Step 5: Commit**

```bash
git add work/duplicate_finder/README.md outputs/duplicate_finder/README.md
git commit -m "chore: finish duplicate photo/video finder"
```

