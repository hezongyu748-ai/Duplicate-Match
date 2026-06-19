# Duplicate File Finder Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a local Windows-friendly tool that scans either an entire drive or a selected folder, finds true duplicate files by content, and opens a clear HTML report showing duplicate groups and safe keep/delete suggestions.

**Architecture:** A small Python CLI app with a Tkinter folder picker and a generated HTML report. The scan pipeline will group candidates by file size first, then confirm duplicates by hashing file contents. The report will be static HTML so the result is easy to view in any browser without extra dependencies.

**Tech Stack:** Python 3 standard library only, Tkinter for folder selection, `unittest` or `pytest`-style tests, HTML/CSS for the report.

---

### Task 1: Define duplicate detection behavior

**Files:**
- Create: `work/duplicate_finder/tests/test_duplicate_detection.py`
- Create: `work/duplicate_finder/duplicate_finder.py`

- [ ] **Step 1: Write the failing test**

```python
from pathlib import Path
from duplicate_finder import find_duplicate_groups


def test_finds_duplicates_by_content_not_name(tmp_path: Path):
    a = tmp_path / "folder_a" / "photo_one.jpg"
    b = tmp_path / "folder_b" / "copy_renamed.png"
    c = tmp_path / "folder_c" / "different.txt"
    a.parent.mkdir()
    b.parent.mkdir()
    c.parent.mkdir()
    a.write_bytes(b"same-bytes")
    b.write_bytes(b"same-bytes")
    c.write_bytes(b"other-bytes")

    groups = find_duplicate_groups([tmp_path])

    assert len(groups) == 1
    assert sorted(p.name for p in groups[0]) == ["copy_renamed.png", "photo_one.jpg"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest work/duplicate_finder/tests/test_duplicate_detection.py -q`
Expected: FAIL because `find_duplicate_groups` does not exist yet.

- [ ] **Step 3: Write minimal implementation**

```python
from __future__ import annotations

from pathlib import Path


def find_duplicate_groups(paths: list[Path]) -> list[list[Path]]:
    return []
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest work/duplicate_finder/tests/test_duplicate_detection.py -q`
Expected: PASS with one duplicate group.

- [ ] **Step 5: Commit**

```bash
git add work/duplicate_finder/tests/test_duplicate_detection.py work/duplicate_finder/duplicate_finder.py
git commit -m "test: define duplicate detection behavior"
```

### Task 2: Implement real scanning and hashing

**Files:**
- Modify: `work/duplicate_finder/duplicate_finder.py`
- Create: `work/duplicate_finder/tests/test_scanning.py`

- [ ] **Step 1: Write the failing test**

```python
from pathlib import Path
from duplicate_finder import scan_paths


def test_scan_paths_recurses_into_nested_directories(tmp_path: Path):
    (tmp_path / "a" / "b").mkdir(parents=True)
    file1 = tmp_path / "a" / "b" / "same.txt"
    file2 = tmp_path / "root_copy.txt"
    file1.write_text("hello", encoding="utf-8")
    file2.write_text("hello", encoding="utf-8")

    groups = scan_paths([tmp_path])

    assert len(groups) == 1
    assert sorted(p.name for p in groups[0]) == ["root_copy.txt", "same.txt"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest work/duplicate_finder/tests/test_scanning.py -q`
Expected: FAIL because recursive scan and hashing are not implemented yet.

- [ ] **Step 3: Write minimal implementation**

```python
from __future__ import annotations

import hashlib
from collections import defaultdict
from pathlib import Path


def _hash_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def scan_paths(paths: list[Path]) -> list[list[Path]]:
    size_buckets: dict[int, list[Path]] = defaultdict(list)
    for base in paths:
        for file_path in base.rglob("*"):
            if file_path.is_file():
                size_buckets[file_path.stat().st_size].append(file_path)

    duplicate_groups: list[list[Path]] = []
    for candidates in size_buckets.values():
        if len(candidates) < 2:
            continue
        hash_buckets: dict[str, list[Path]] = defaultdict(list)
        for file_path in candidates:
            hash_buckets[_hash_file(file_path)].append(file_path)
        for group in hash_buckets.values():
            if len(group) > 1:
                duplicate_groups.append(sorted(group))
    return duplicate_groups
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest work/duplicate_finder/tests/test_scanning.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add work/duplicate_finder/duplicate_finder.py work/duplicate_finder/tests/test_scanning.py
git commit -m "feat: scan folders for duplicate files"
```

### Task 3: Generate a readable HTML report

**Files:**
- Create: `work/duplicate_finder/tests/test_report.py`
- Create: `work/duplicate_finder/report.py`

- [ ] **Step 1: Write the failing test**

```python
from pathlib import Path
from report import render_report


def test_render_report_includes_group_summary(tmp_path: Path):
    report = render_report(
        duplicate_groups=[[tmp_path / "a.txt", tmp_path / "b.txt"]],
        scanned_roots=[tmp_path],
    )

    assert "Duplicate File Report" in report
    assert "a.txt" in report
    assert "b.txt" in report
    assert "2 files" in report
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest work/duplicate_finder/tests/test_report.py -q`
Expected: FAIL because `render_report` does not exist yet.

- [ ] **Step 3: Write minimal implementation**

```python
from __future__ import annotations

from pathlib import Path


def render_report(duplicate_groups: list[list[Path]], scanned_roots: list[Path]) -> str:
    lines = ["<html><head><title>Duplicate File Report</title></head><body>"]
    lines.append("<h1>Duplicate File Report</h1>")
    lines.append("<p>Scanned roots: " + ", ".join(str(p) for p in scanned_roots) + "</p>")
    for index, group in enumerate(duplicate_groups, start=1):
        lines.append(f"<h2>Group {index} - {len(group)} files</h2>")
        lines.append("<ul>")
        for path in group:
            lines.append(f"<li>{path}</li>")
        lines.append("</ul>")
    lines.append("</body></html>")
    return "\n".join(lines)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest work/duplicate_finder/tests/test_report.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add work/duplicate_finder/report.py work/duplicate_finder/tests/test_report.py
git commit -m "feat: render duplicate file report"
```

### Task 4: Add the interactive user entrypoint

**Files:**
- Create: `work/duplicate_finder/tests/test_cli.py`
- Create: `work/duplicate_finder/__main__.py`
- Modify: `work/duplicate_finder/duplicate_finder.py`

- [ ] **Step 1: Write the failing test**

```python
from duplicate_finder import build_target_roots


def test_build_target_roots_accepts_drive_or_folder():
    assert build_target_roots("C:\\") == ["C:\\"]
    assert build_target_roots("C:\\Users\\hello\\Downloads") == ["C:\\Users\\hello\\Downloads"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest work/duplicate_finder/tests/test_cli.py -q`
Expected: FAIL because `build_target_roots` does not exist yet.

- [ ] **Step 3: Write minimal implementation**

```python
from __future__ import annotations

from pathlib import Path


def build_target_roots(raw_path: str) -> list[str]:
    path = Path(raw_path)
    return [str(path)]
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest work/duplicate_finder/tests/test_cli.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add work/duplicate_finder/__main__.py work/duplicate_finder/duplicate_finder.py work/duplicate_finder/tests/test_cli.py
git commit -m "feat: add interactive entrypoint"
```

### Task 5: End-to-end verification and packaging

**Files:**
- Modify: `work/duplicate_finder/duplicate_finder.py`
- Modify: `work/duplicate_finder/report.py`
- Create: `work/duplicate_finder/run_duplicate_finder.bat`
- Create: `work/duplicate_finder/README.md`

- [ ] **Step 1: Run the full test suite**

Run: `python -m pytest work/duplicate_finder/tests -q`
Expected: All tests pass.

- [ ] **Step 2: Generate a sample report**

Run: `python -m duplicate_finder "C:\\Users\\hello\\Downloads"`
Expected: A browser-openable HTML report is created in the output folder.

- [ ] **Step 3: Add a one-click launcher**

```bat
@echo off
python -m duplicate_finder
pause
```

- [ ] **Step 4: Document usage**

```md
# Duplicate File Finder

Run `run_duplicate_finder.bat`, choose a drive or folder, and open the generated HTML report.
```

- [ ] **Step 5: Commit**

```bash
git add work/duplicate_finder/run_duplicate_finder.bat work/duplicate_finder/README.md
git commit -m "chore: finish duplicate file finder tool"
```
