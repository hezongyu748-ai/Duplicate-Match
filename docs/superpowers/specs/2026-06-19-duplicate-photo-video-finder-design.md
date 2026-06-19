# Duplicate Photo/Video Finder Design

**Goal:** Build a Windows desktop tool that scans a drive root or chosen folder, finds exact duplicate photos and videos by file content, and lets the user review the results in a single window without deleting anything.

**Architecture:** Keep the duplicate detection engine separate from the GUI. The engine will recursively scan selected roots, filter to image/video extensions, bucket by size, then verify duplicates with SHA-256 hashes. A Tkinter desktop front end will provide path selection, file-type filters, progress feedback, and a grouped results view with file actions such as open file, open location, and copy path.

**Tech Stack:** Python 3 standard library only, Tkinter for the desktop UI, unittest for behavior tests, HTML for optional export reports.

---

## Requirements

- The user can scan either a whole drive root like `C:\` or a single folder.
- The tool only finds exact duplicates, not visually similar media.
- The user can filter the scan to images, videos, or both.
- The UI must be easier than command line use.
- The result view must be direct and readable, with duplicate groups visible in the app.
- The tool must not delete files.

## UX Outline

- Top area: choose scan root, choose file type filters, start scan.
- Middle area: progress and scan status.
- Main results area: duplicate groups list.
- Detail area: files inside the selected duplicate group.
- Action buttons: open file, open containing folder, copy path, export report.

## Implementation Notes

- Keep the scan engine testable without the GUI.
- Preserve the HTML report as an optional export, not the primary interface.
- If the UI is launched with no path selected, prompt the user with a folder picker.
- Use simple, explicit extension lists for photo and video filters so behavior is easy to understand.

