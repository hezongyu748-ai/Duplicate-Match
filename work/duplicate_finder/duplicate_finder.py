from __future__ import annotations

from app import run_app
from report import render_report
from scanner import analyze_scan, build_media_types, scan_duplicates


def main() -> int:
    run_app()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
