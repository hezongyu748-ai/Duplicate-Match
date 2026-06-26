from __future__ import annotations

from html import escape
from pathlib import Path

from scanner import FolderMatch


TEXTS: dict[str, dict[str, str]] = {
    "en": {
        "lang": "en",
        "title": "Duplicate Match Report",
        "scanned_roots": "Scanned roots",
        "summary": "{groups} duplicate groups, {files} duplicate files, {folders} folder matches",
        "group_title": "Group {index} - {count} files",
        "group_meta": "These files have identical content. Keep one copy and review the rest.",
        "keep": "Keep",
        "folder_matches_title": "Folder matches",
        "folder_matches_meta": "These folders share enough exact file-content matches to cross the selected threshold. The smaller folder is marked as the delete candidate.",
        "match": "Match",
        "ratio": "Ratio",
        "shared_files": "Shared files",
        "delete_candidate": "Delete candidate",
        "shared_file_examples": "Shared file examples:",
    },
    "zh": {
        "lang": "zh-CN",
        "title": "重复匹配报告",
        "scanned_roots": "扫描路径",
        "summary": "{groups} 个重复组，{files} 个重复文件，{folders} 个文件夹匹配",
        "group_title": "第 {index} 组 - {count} 个文件",
        "group_meta": "这些文件内容完全一致。保留一份即可，其余请自行检查。",
        "keep": "保留",
        "folder_matches_title": "文件夹匹配",
        "folder_matches_meta": "这些文件夹共享了足够多的完全一致文件，达到了你设置的阈值。较小的文件夹会被标记为删除对象。",
        "match": "匹配",
        "ratio": "比例",
        "shared_files": "共享文件",
        "delete_candidate": "删除候选",
        "shared_file_examples": "共享文件示例：",
    },
}


def _tr(language: str, key: str, **kwargs: object) -> str:
    template = TEXTS.get(language, TEXTS["en"]).get(key, TEXTS["en"].get(key, key))
    return template.format(**kwargs)


def render_report(
    duplicate_groups: list[list[Path]],
    scanned_roots: list[Path],
    keep_choices: dict[int, Path] | None = None,
    folder_matches: list[FolderMatch] | None = None,
    language: str = "en",
) -> str:
    keep_choices = keep_choices or {}
    folder_matches = folder_matches or []
    lang = language if language in TEXTS else "en"
    total_duplicate_files = sum(len(group) for group in duplicate_groups)
    total_duplicate_groups = len(duplicate_groups)
    total_folder_matches = len(folder_matches)

    parts: list[str] = [
        "<!doctype html>",
        f"<html lang='{TEXTS[lang]['lang']}'>",
        "<head>",
        "<meta charset='utf-8'>",
        "<meta name='viewport' content='width=device-width, initial-scale=1'>",
        f"<title>{_tr(lang, 'title')}</title>",
        "<style>",
        "body{font-family:Segoe UI,Arial,sans-serif;margin:32px;background:#f7f7fb;color:#1f2937}",
        ".card{background:#fff;border:1px solid #e5e7eb;border-radius:16px;padding:20px;margin:16px 0;box-shadow:0 6px 24px rgba(15,23,42,.06)}",
        "h1{margin:0 0 8px}",
        "h2{margin:0 0 12px;font-size:18px}",
        "ul{margin:0;padding-left:20px}",
        "li{margin:6px 0;word-break:break-all}",
        ".meta{color:#6b7280}",
        ".keep{display:inline-block;margin-left:8px;padding:2px 8px;border-radius:999px;background:#dcfce7;color:#166534;font-size:12px}",
        ".table{width:100%;border-collapse:collapse;margin-top:12px}",
        ".table th,.table td{border-bottom:1px solid #e5e7eb;padding:10px 8px;text-align:left;vertical-align:top;word-break:break-all}",
        ".table th{background:#f8fafc;font-size:13px}",
        ".ratio{font-weight:700;color:#0f172a}",
        ".samples{margin:10px 0 0;padding-left:20px}",
        "</style>",
        "</head>",
        "<body>",
        f"<h1>{_tr(lang, 'title')}</h1>",
        f"<p class='meta'>{_tr(lang, 'scanned_roots')}: {escape(', '.join(str(path) for path in scanned_roots))}</p>",
        f"<p class='meta'>{_tr(lang, 'summary', groups=total_duplicate_groups, files=total_duplicate_files, folders=total_folder_matches)}</p>",
    ]

    for index, group in enumerate(duplicate_groups):
        keep_path = keep_choices.get(index)
        parts.append("<section class='card'>")
        parts.append(f"<h2>{_tr(lang, 'group_title', index=index + 1, count=len(group))}</h2>")
        parts.append(f"<p class='meta'>{_tr(lang, 'group_meta')}</p>")
        parts.append("<ul>")
        for path in group:
            escaped_path = escape(str(path))
            file_uri = escape(path.resolve().as_uri(), quote=True)
            badge = f" <span class='keep'>{_tr(lang, 'keep')}</span>" if keep_path is not None and path == keep_path else ""
            parts.append(f"<li><a href='{file_uri}'>{escaped_path}</a>{badge}</li>")
        parts.append("</ul>")
        parts.append("</section>")

    if folder_matches:
        parts.append("<section class='card'>")
        parts.append(f"<h2>{_tr(lang, 'folder_matches_title')}</h2>")
        parts.append(f"<p class='meta'>{_tr(lang, 'folder_matches_meta')}</p>")
        parts.append("<table class='table'>")
        parts.append(
            f"<thead><tr><th>{_tr(lang, 'match')}</th><th>{_tr(lang, 'ratio')}</th><th>{_tr(lang, 'shared_files')}</th><th>{_tr(lang, 'delete_candidate')}</th></tr></thead>"
        )
        parts.append("<tbody>")
        for match in folder_matches:
            parts.append("<tr>")
            parts.append(f"<td>{escape(str(match.left_folder))} -> {escape(str(match.right_folder))}</td>")
            parts.append(f"<td class='ratio'>{match.match_ratio:.0%}</td>")
            parts.append(f"<td>{match.shared_files}</td>")
            parts.append(f"<td>{escape(str(match.delete_candidate))}</td>")
            parts.append("</tr>")
            if match.shared_samples:
                parts.append("<tr><td colspan='4'>")
                parts.append("<ul class='samples'>")
                for left_sample, right_sample in match.shared_samples:
                    parts.append(
                        f"<li>{escape(left_sample.name)} -> {escape(right_sample.name)}"
                        f" <span class='meta'>({escape(str(left_sample))} | {escape(str(right_sample))})</span></li>"
                    )
                parts.append("</ul>")
                parts.append("</td></tr>")
        parts.append("</tbody></table>")
        parts.append("</section>")

    parts.extend(["</body>", "</html>"])
    return "\n".join(parts)
