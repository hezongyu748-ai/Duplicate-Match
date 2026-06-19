from __future__ import annotations

from html import escape
from pathlib import Path


def render_report(
    duplicate_groups: list[list[Path]],
    scanned_roots: list[Path],
    keep_choices: dict[int, Path] | None = None,
) -> str:
    keep_choices = keep_choices or {}
    total_duplicate_files = sum(len(group) for group in duplicate_groups)
    total_duplicate_groups = len(duplicate_groups)

    parts: list[str] = [
        "<!doctype html>",
        "<html lang='zh-CN'>",
        "<head>",
        "<meta charset='utf-8'>",
        "<meta name='viewport' content='width=device-width, initial-scale=1'>",
        "<title>Duplicate Match Report</title>",
        "<style>",
        "body{font-family:Segoe UI,Arial,sans-serif;margin:32px;background:#f7f7fb;color:#1f2937}",
        ".card{background:#fff;border:1px solid #e5e7eb;border-radius:16px;padding:20px;margin:16px 0;box-shadow:0 6px 24px rgba(15,23,42,.06)}",
        "h1{margin:0 0 8px}",
        "h2{margin:0 0 12px;font-size:18px}",
        "ul{margin:0;padding-left:20px}",
        "li{margin:6px 0;word-break:break-all}",
        ".meta{color:#6b7280}",
        ".keep{display:inline-block;margin-left:8px;padding:2px 8px;border-radius:999px;background:#dcfce7;color:#166534;font-size:12px}",
        "</style>",
        "</head>",
        "<body>",
        "<h1>Duplicate Match Report</h1>",
        f"<p class='meta'>Scanned roots: {escape(', '.join(str(path) for path in scanned_roots))}</p>",
        f"<p class='meta'>{total_duplicate_groups} duplicate groups, {total_duplicate_files} duplicate files</p>",
    ]

    for index, group in enumerate(duplicate_groups):
        keep_path = keep_choices.get(index)
        parts.append("<section class='card'>")
        parts.append(f"<h2>Group {index + 1} - {len(group)} files</h2>")
        parts.append("<p class='meta'>These files have identical content. Keep one copy and review the rest.</p>")
        parts.append("<ul>")
        for path in group:
            escaped_path = escape(str(path))
            file_uri = escape(path.resolve().as_uri(), quote=True)
            badge = " <span class='keep'>保留</span>" if keep_path is not None and path == keep_path else ""
            parts.append(f"<li><a href='{file_uri}'>{escaped_path}</a>{badge}</li>")
        parts.append("</ul>")
        parts.append("</section>")

    parts.extend(["</body>", "</html>"])
    return "\n".join(parts)
