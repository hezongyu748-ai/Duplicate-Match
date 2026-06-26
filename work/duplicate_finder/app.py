from __future__ import annotations

import os
import queue
import subprocess
import threading
import tkinter as tk
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from PIL import ImageTk

from media_preview import extract_video_info, load_image_thumbnail
from file_ops import move_to_recycle_bin, prune_groups_after_removal
from report import render_report
from scanner import FolderMatch, analyze_scan, build_media_types


def _human_size(num_bytes: int) -> str:
    units = ["B", "KB", "MB", "GB", "TB"]
    value = float(num_bytes)
    for unit in units:
        if value < 1024 or unit == units[-1]:
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024
    return f"{value:.1f} TB"


def _format_duration(seconds: float) -> str:
    if seconds <= 0:
        return "Unknown"
    total = int(round(seconds))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def _open_path(path: Path) -> None:
    if os.name == "nt":
        os.startfile(str(path))  # type: ignore[attr-defined]
        return
    subprocess.Popen(["xdg-open", str(path)])


def _open_folder(path: Path) -> None:
    folder = path if path.is_dir() else path.parent
    if os.name == "nt":
        os.startfile(str(folder))  # type: ignore[attr-defined]
        return
    subprocess.Popen(["xdg-open", str(folder)])


TEXTS: dict[str, dict[str, str]] = {
    "en": {
        "app_title": "Duplicate Match",
        "language": "Language",
        "language_zh": "Chinese",
        "language_en": "English",
        "scan_options": "Scan Options",
        "source_a": "Source A",
        "source_b": "Source B",
        "browse": "Browse...",
        "start_scan": "Start Scan",
        "images": "Images",
        "videos": "Videos",
        "documents": "Documents (PDF/DOCX)",
        "minimum_size": "Minimum size (KB)",
        "export_html": "Export HTML",
        "folder_similarity_threshold": "Folder similarity threshold (%)",
        "minimum_shared_files": "Minimum shared files",
        "duplicate_groups": "Duplicate Groups",
        "files_in_group": "Files in Group",
        "preview_and_actions": "Preview and Actions",
        "select_keep_hint": "Select keep to compare the other files in the group.",
        "delete_selected_file": "Delete Selected File",
        "preview_hint": "Select a picture to preview the thumbnail\nSelect a video to view details.",
        "preview_info": "Preview Info",
        "select_file_details": "Select a file to see its name, size, path, and video info.",
        "open_file": "Open File",
        "open_folder": "Open Containing Folder",
        "copy_path": "Copy Path",
        "folder_similarity": "Folder Similarity",
        "delete_smaller_folder": "Delete Smaller Folder to Recycle Bin",
        "preview": "Preview",
        "current_keep_not_selected": "Current keep: not selected",
        "folder_similarity_not_selected": "Folder similarity: not selected",
        "choose_scan_root": "Choose a drive root or folder to scan",
        "choose_second_root": "Choose the second drive root or folder",
        "path_required_title": "Path required",
        "path_required_body": "Please choose at least one drive root or folder.",
        "missing_path_title": "Missing path",
        "missing_path_body": "These paths do not exist:\n{paths}",
        "choose_file_types_title": "Choose file types",
        "choose_file_types_body": "Please check at least one of images, videos, or documents.",
        "invalid_size_title": "Invalid size",
        "invalid_size_body": "Minimum size must be a number in KB.",
        "invalid_threshold_title": "Invalid threshold",
        "invalid_threshold_ratio_body": "Folder similarity threshold must be a number from 0 to 100.",
        "invalid_threshold_count_body": "Minimum shared files must be a number.",
        "scanning_start": "Scanning and hashing candidates...",
        "no_images_found": "No images or videos found to scan.",
        "counted_candidates": "Counted {total} candidate files, now verifying duplicates.",
        "hashing_candidates": "Hashing candidates: {current}/{total}",
        "scanning": "Scanning: {current}/{total}",
        "scan_complete": "Scan complete.",
        "scan_complete_report_generated": "Scan complete, report generated: {report_path}",
        "found_groups": "Found {count} duplicate groups. Click one on the left to review files.",
        "folder_similarity_groups": "Folder similarity: {count} groups",
        "folder_similarity_no_results": "Folder similarity: no results yet",
        "folder_similarity_ratio_shared": "Folder similarity: {ratio:.0%}, shared files: {shared}",
        "select_a_file_title": "Select a file",
        "click_file_first": "Please click a file first.",
        "confirm_delete_title": "Confirm delete",
        "confirm_delete_body": "Send this file to the Recycle Bin?\n\n{name}\n{path}",
        "delete_failed_title": "Delete failed",
        "delete_failed_body": "Could not send the file to the Recycle Bin.\n\n{path}\n\nReason: {reason}",
        "select_match_title": "Select a match",
        "select_match_body": "Please select a folder match first.",
        "confirm_folder_delete_title": "Confirm folder delete",
        "confirm_folder_delete_body": "Send the smaller folder to the Recycle Bin?\n\n{path}",
        "delete_folder_failed_body": "Could not send the folder to the Recycle Bin.\n\n{path}\n\nReason: {reason}",
        "deleted_folder_and_updated_report": "Deleted folder and updated report: {report_path}",
        "copied_path": "Copied path: {path}",
        "no_results_title": "No results",
        "no_results_body": "Please run a scan first.",
        "exported_report": "Exported report: {report_path}",
        "updated_report": "Updated report: {report_path}",
        "no_groups_left": "There are no duplicate groups left.",
        "this_area_shows_files": "This area shows the files in the selected duplicate group.",
        "keep": "Keep",
        "file_name": "File Name",
        "size": "Size",
        "path": "Path",
        "unreadable": "Unreadable",
        "image_preview": "Image Preview",
        "document_info": "Document Info",
        "file_info": "File Info",
        "video_info": "Video Info",
        "preview_failed": "Preview failed",
        "unable_to_preview": "Unable to preview this file:\n{path}\n\nReason: {reason}",
        "source": "Source",
        "source_n": "Source {index}",
        "document_file_text_info": "Document file\n(text info only)",
        "image_file_directly_previewable": "This is a directly previewable image file.",
        "documents_exact_content": "PDF and DOCX are compared by exact file content.",
        "file_type_no_thumbnail": "This file type does not support thumbnail preview.",
        "preview_not_supported": "Preview not supported",
        "video_file_information_shown_below": "Video file\n(information shown below)",
        "folder_similarity_no_thumbnail": "Folder similarity\n(no thumbnail)",
        "resolution": "Resolution",
        "resolution_unknown": "Resolution: unknown",
        "fps": "FPS",
        "fps_unknown": "FPS: unknown",
        "frame_count": "Frame count",
        "frame_count_unknown": "Frame count: unknown",
        "duration": "Duration",
        "file_count": "file count",
        "folder_matches_header": "Folder matches",
        "folder_matches_meta": "These folders share enough exact file-content matches to cross the selected threshold. The smaller folder is marked as the delete candidate.",
        "match": "Match",
        "shared_files": "Shared files",
        "delete_candidate": "Delete candidate",
        "shared_file_examples": "Shared file examples:",
        "group_label": "Group {index} | {count} files | {size}",
    },
    "zh": {
        "app_title": "Duplicate Match",
        "language": "语言",
        "language_zh": "中文",
        "language_en": "English",
        "scan_options": "扫描条件",
        "source_a": "来源A",
        "source_b": "来源B",
        "browse": "浏览...",
        "start_scan": "开始扫描",
        "images": "图片",
        "videos": "视频",
        "documents": "文档（PDF/DOCX）",
        "minimum_size": "最小大小 (KB)",
        "export_html": "导出 HTML",
        "folder_similarity_threshold": "文件夹高匹配阈值 (%)",
        "minimum_shared_files": "最少共享文件数",
        "duplicate_groups": "重复组",
        "files_in_group": "组内文件",
        "preview_and_actions": "预览与操作",
        "select_keep_hint": "勾选“保留”后，其他同组文件仍可继续查看对比。",
        "delete_selected_file": "删除选中项",
        "preview_hint": "选择图片可查看缩略图\n选择视频可查看信息",
        "preview_info": "预览信息",
        "select_file_details": "选择一个文件后，这里会显示文件名、大小、路径以及视频信息。",
        "open_file": "打开文件",
        "open_folder": "打开所在文件夹",
        "copy_path": "复制路径",
        "folder_similarity": "文件夹高匹配",
        "delete_smaller_folder": "把较小文件夹送回收站",
        "preview": "预览",
        "current_keep_not_selected": "当前保留：未选择",
        "folder_similarity_not_selected": "文件夹高匹配：未选择",
        "choose_scan_root": "选择要扫描的磁盘根目录或文件夹",
        "choose_second_root": "选择第二个磁盘根目录或文件夹",
        "path_required_title": "需要路径",
        "path_required_body": "请先选择至少一个磁盘根目录或文件夹。",
        "missing_path_title": "路径不存在",
        "missing_path_body": "找不到这些路径：\n{paths}",
        "choose_file_types_title": "请选择类型",
        "choose_file_types_body": "至少要勾选图片、视频或文档中的一种。",
        "invalid_size_title": "最小大小无效",
        "invalid_size_body": "最小大小必须是数字，单位是 KB。",
        "invalid_threshold_title": "阈值无效",
        "invalid_threshold_ratio_body": "文件夹高匹配阈值必须是 0 到 100 之间的数字。",
        "invalid_threshold_count_body": "最少共享文件数必须是数字。",
        "scanning_start": "正在扫描并校验候选文件...",
        "no_images_found": "没有找到可扫描的图片或视频。",
        "counted_candidates": "已统计到 {total} 个候选文件，开始校验重复内容。",
        "hashing_candidates": "正在校验候选文件：{current}/{total}",
        "scanning": "正在扫描：{current}/{total}",
        "scan_complete": "扫描完成。",
        "scan_complete_report_generated": "扫描完成，已生成报告：{report_path}",
        "found_groups": "发现 {count} 个重复组。点左边任意一组可查看文件。",
        "folder_similarity_groups": "文件夹高匹配：{count} 组",
        "folder_similarity_no_results": "文件夹高匹配：暂无结果",
        "folder_similarity_ratio_shared": "文件夹高匹配：{ratio:.0%}，共享文件数：{shared}",
        "select_a_file_title": "请选择文件",
        "click_file_first": "先点选一个文件再继续。",
        "confirm_delete_title": "确认删除",
        "confirm_delete_body": "确定要把这个文件放进回收站吗？\n\n{name}\n{path}",
        "delete_failed_title": "删除失败",
        "delete_failed_body": "没能把文件放进回收站。\n\n{path}\n\n原因：{reason}",
        "select_match_title": "请选择匹配项",
        "select_match_body": "请先选择一个文件夹匹配项。",
        "confirm_folder_delete_title": "确认文件夹删除",
        "confirm_folder_delete_body": "确定要把较小的文件夹放进回收站吗？\n\n{path}",
        "delete_folder_failed_body": "没能把文件夹放进回收站。\n\n{path}\n\n原因：{reason}",
        "deleted_folder_and_updated_report": "已删除文件夹并更新报告：{report_path}",
        "copied_path": "已复制路径：{path}",
        "no_results_title": "没有结果",
        "no_results_body": "请先扫描一次，再导出报告。",
        "exported_report": "已导出报告：{report_path}",
        "updated_report": "已更新报告：{report_path}",
        "no_groups_left": "当前没有重复组了。",
        "this_area_shows_files": "这里会显示你选中的重复组里的文件。",
        "keep": "保留",
        "file_name": "文件名",
        "size": "大小",
        "path": "路径",
        "unreadable": "无法读取",
        "image_preview": "图片预览",
        "document_info": "文档信息",
        "file_info": "文件信息",
        "video_info": "视频信息",
        "preview_failed": "预览失败",
        "unable_to_preview": "无法预览这个文件：\n{path}\n\n原因：{reason}",
        "source": "来源",
        "source_n": "来源{index}",
        "document_file_text_info": "文档文件\n（显示文本信息）",
        "image_file_directly_previewable": "这是可直接预览的图片文件。",
        "documents_exact_content": "PDF 和 DOCX 按字节完全一致来查重。",
        "file_type_no_thumbnail": "当前仅对图片显示缩略图，对视频和文档显示信息。",
        "preview_not_supported": "不支持预览此类型",
        "video_file_information_shown_below": "视频文件\n（显示信息）",
        "folder_similarity_no_thumbnail": "文件夹高匹配\n（无缩略图）",
        "resolution": "分辨率",
        "resolution_unknown": "分辨率：未知",
        "fps": "帧率",
        "fps_unknown": "帧率：未知",
        "frame_count": "总帧数",
        "frame_count_unknown": "总帧数：未知",
        "duration": "时长",
        "file_count": "文件数",
        "folder_matches_header": "文件夹匹配",
        "folder_matches_meta": "这些文件夹共享了足够多的完全一致文件，达到了你设置的阈值。较小的文件夹会被标记为删除对象。",
        "match": "匹配",
        "shared_files": "共享文件",
        "delete_candidate": "删除候选",
        "shared_file_examples": "共享文件示例：",
        "group_label": "第 {index} 组 | {count} 个文件 | {size}",
    },
}


class ScrollableFrame(ttk.Frame):
    def __init__(self, master: tk.Widget, *, height: int | None = None) -> None:
        super().__init__(master)
        self.canvas = tk.Canvas(self, highlightthickness=0, height=height, borderwidth=0)
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas)
        self._window = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")

        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")

        self.inner.bind("<Configure>", self._on_inner_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.canvas.bind("<Enter>", self._bind_mousewheel)
        self.canvas.bind("<Leave>", self._unbind_mousewheel)

    def _on_inner_configure(self, _event: tk.Event) -> None:
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas_configure(self, event: tk.Event) -> None:
        self.canvas.itemconfigure(self._window, width=event.width)

    def _bind_mousewheel(self, _event: tk.Event) -> None:
        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)

    def _unbind_mousewheel(self, _event: tk.Event) -> None:
        self.canvas.unbind_all("<MouseWheel>")

    def _on_mousewheel(self, event: tk.Event) -> None:
        self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")


@dataclass
class ScanResult:
    roots: list[Path]
    media_types: set[str]
    min_size_bytes: int
    duplicate_groups: list[list[Path]]
    folder_similarity_threshold: float
    folder_similarity_min_shared_files: int
    folder_matches: list[FolderMatch]


class DuplicateFinderApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.lang_var = tk.StringVar(value="zh")
        self.root.title(self._tr("app_title"))
        self.root.geometry("1380x860")
        self.root.minsize(1160, 720)

        self.scan_root_var = tk.StringVar()
        self.scan_root_b_var = tk.StringVar()
        self.images_var = tk.BooleanVar(value=True)
        self.videos_var = tk.BooleanVar(value=True)
        self.documents_var = tk.BooleanVar(value=True)
        self.min_size_kb_var = tk.StringVar(value="500")
        self.folder_similarity_var = tk.StringVar(value="80")
        self.folder_similarity_min_files_var = tk.StringVar(value="3")
        self.status_var = tk.StringVar(value="")
        self.progress_label_var = tk.StringVar(value="0%")
        self.keep_var = tk.StringVar()
        self.folder_match_summary_var = tk.StringVar(value="")
        self.keep_summary_var = tk.StringVar(value="")

        self._events: queue.Queue[dict] = queue.Queue()
        self._scan_thread: threading.Thread | None = None
        self._scan_result: ScanResult | None = None
        self._groups: list[list[Path]] = []
        self._selected_group_index: int | None = None
        self._selected_file_path: Path | None = None
        self._selected_folder_match_index: int | None = None
        self._keep_choices: dict[int, Path] = {}
        self._scan_roots: list[Path] = []
        self._folder_matches: list[FolderMatch] = []
        self._thumbnail_photo: ImageTk.PhotoImage | None = None

        self._build_ui()

    def _lang(self) -> str:
        code = self.lang_var.get().strip()
        return code if code in TEXTS else "en"

    def _tr(self, key: str, **kwargs: object) -> str:
        template = TEXTS[self._lang()].get(key, TEXTS["en"].get(key, key))
        return template.format(**kwargs)

    def _build_ui(self) -> None:
        outer = ttk.Frame(self.root, padding=12)
        outer.pack(fill="both", expand=True)

        language_row = ttk.Frame(outer)
        language_row.pack(fill="x", pady=(0, 8))
        ttk.Label(language_row, text=self._tr("language")).pack(side="left", padx=(0, 6))
        self.language_combo = ttk.Combobox(
            language_row,
            state="readonly",
            width=10,
            values=["中文", "English"],
        )
        self.language_combo.pack(side="left")
        self.language_combo.current(0 if self._lang() == "zh" else 1)
        self.language_combo.bind("<<ComboboxSelected>>", self.on_language_selected)

        controls = ttk.LabelFrame(outer, text=self._tr("scan_options"), padding=12)
        controls.pack(fill="x")
        self.controls_frame = controls

        path_row = ttk.Frame(controls)
        path_row.pack(fill="x")
        self.source_a_label = ttk.Label(path_row, text=self._tr("source_a"))
        self.source_a_label.pack(side="left", padx=(0, 6))
        ttk.Entry(path_row, textvariable=self.scan_root_var).pack(side="left", fill="x", expand=True)
        self.browse_a_button = ttk.Button(path_row, text=self._tr("browse"), command=self.choose_root_a)
        self.browse_a_button.pack(side="left", padx=(8, 0))

        path_row_b = ttk.Frame(controls)
        path_row_b.pack(fill="x", pady=(8, 0))
        self.source_b_label = ttk.Label(path_row_b, text=self._tr("source_b"))
        self.source_b_label.pack(side="left", padx=(0, 6))
        ttk.Entry(path_row_b, textvariable=self.scan_root_b_var).pack(side="left", fill="x", expand=True)
        self.browse_b_button = ttk.Button(path_row_b, text=self._tr("browse"), command=self.choose_root_b)
        self.browse_b_button.pack(side="left", padx=(8, 0))
        self.start_scan_button = ttk.Button(path_row_b, text=self._tr("start_scan"), command=self.start_scan)
        self.start_scan_button.pack(side="left", padx=(8, 0))

        filter_row = ttk.Frame(controls)
        filter_row.pack(fill="x", pady=(10, 0))
        self.images_check = ttk.Checkbutton(filter_row, text=self._tr("images"), variable=self.images_var)
        self.images_check.pack(side="left")
        self.videos_check = ttk.Checkbutton(filter_row, text=self._tr("videos"), variable=self.videos_var)
        self.videos_check.pack(side="left", padx=(12, 0))
        self.documents_check = ttk.Checkbutton(filter_row, text=self._tr("documents"), variable=self.documents_var)
        self.documents_check.pack(side="left", padx=(12, 0))

        self.minimum_size_label = ttk.Label(filter_row, text=self._tr("minimum_size"))
        self.minimum_size_label.pack(side="left", padx=(24, 6))
        self.min_size_spin = tk.Spinbox(
            filter_row,
            from_=0,
            to=10_000_000,
            width=10,
            textvariable=self.min_size_kb_var,
            justify="right",
        )
        self.min_size_spin.pack(side="left")

        self.export_button = ttk.Button(filter_row, text=self._tr("export_html"), command=self.export_report, state="disabled")
        self.export_button.pack(side="right")
        folder_row = ttk.Frame(controls)
        folder_row.pack(fill="x", pady=(8, 0))
        self.folder_similarity_label = ttk.Label(folder_row, text=self._tr("folder_similarity_threshold"))
        self.folder_similarity_label.pack(side="left")
        self.folder_similarity_spin = tk.Spinbox(
            folder_row,
            from_=0,
            to=100,
            width=6,
            textvariable=self.folder_similarity_var,
            justify="right",
        )
        self.folder_similarity_spin.pack(side="left", padx=(6, 0))
        self.minimum_shared_files_label = ttk.Label(folder_row, text=self._tr("minimum_shared_files"))
        self.minimum_shared_files_label.pack(side="left", padx=(24, 6))
        self.folder_similarity_min_files_spin = tk.Spinbox(
            folder_row,
            from_=1,
            to=100_000,
            width=8,
            textvariable=self.folder_similarity_min_files_var,
            justify="right",
        )
        self.folder_similarity_min_files_spin.pack(side="left")

        status_row = ttk.Frame(controls)
        status_row.pack(fill="x", pady=(10, 0))
        self.progress = ttk.Progressbar(status_row, mode="determinate", maximum=100)
        self.progress.pack(side="left", fill="x", expand=True)
        ttk.Label(status_row, textvariable=self.progress_label_var, width=6, anchor="e").pack(side="left", padx=(8, 0))
        ttk.Label(status_row, textvariable=self.status_var).pack(side="left", padx=(12, 0))

        body = ttk.Panedwindow(outer, orient=tk.HORIZONTAL)
        body.pack(fill="both", expand=True, pady=(12, 0))

        groups_frame = ttk.Labelframe(body, text=self._tr("duplicate_groups"))
        files_frame = ttk.Labelframe(body, text=self._tr("files_in_group"))
        preview_frame = ttk.Labelframe(body, text=self._tr("preview_and_actions"))
        self.groups_frame = groups_frame
        self.files_frame = files_frame
        self.preview_frame = preview_frame
        body.add(groups_frame, weight=2)
        body.add(files_frame, weight=4)
        body.add(preview_frame, weight=4)

        self.group_list = tk.Listbox(groups_frame, activestyle="dotbox")
        group_scrollbar = ttk.Scrollbar(groups_frame, orient="vertical", command=self.group_list.yview)
        self.group_list.configure(yscrollcommand=group_scrollbar.set)
        self.group_list.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=8)
        group_scrollbar.pack(side="right", fill="y", padx=(0, 8), pady=8)
        self.group_list.bind("<<ListboxSelect>>", self.on_group_selected)

        file_header = ttk.Frame(files_frame)
        file_header.pack(fill="x", padx=8, pady=(8, 4))
        self.keep_hint_label = ttk.Label(file_header, text=self._tr("select_keep_hint"))
        self.keep_hint_label.pack(side="left")
        ttk.Label(file_header, textvariable=self.keep_summary_var).pack(side="right")

        self.files_scroll = ScrollableFrame(files_frame)
        self.files_scroll.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self.file_rows_container = self.files_scroll.inner

        file_actions = ttk.Frame(files_frame)
        file_actions.pack(fill="x", padx=8, pady=(0, 8))
        self.delete_button = ttk.Button(file_actions, text=self._tr("delete_selected_file"), command=self.delete_selected_file)
        self.delete_button.pack(side="left")

        self.preview_scroll = ScrollableFrame(preview_frame)
        self.preview_scroll.pack(fill="both", expand=True, padx=8, pady=8)
        self.preview_container = self.preview_scroll.inner

        self.preview_layout = ttk.Frame(self.preview_container)
        self.preview_layout.pack(fill="x", expand=True)

        self.preview_left = ttk.Frame(self.preview_layout, width=420, height=340)
        self.preview_left.pack(side="left", fill="both", expand=False)
        self.preview_left.pack_propagate(False)

        self.thumbnail_label = tk.Label(
            self.preview_left,
            text=self._tr("preview_hint"),
            justify="center",
            anchor="center",
            background="#f2f4f8",
            relief="groove",
            padx=16,
            pady=16,
        )
        self.thumbnail_label.pack(fill="both", expand=True)

        self.preview_right = ttk.Frame(self.preview_layout)
        self.preview_right.pack(side="left", fill="both", expand=True, padx=(12, 0))

        self.preview_title = ttk.Label(self.preview_right, text=self._tr("preview_info"), font=("", 11, "bold"))
        self.preview_title.pack(anchor="w")

        self.preview_details = ttk.Label(
            self.preview_right,
            text=self._tr("select_file_details"),
            justify="left",
            wraplength=420,
        )
        self.preview_details.pack(fill="x", expand=False, pady=(8, 12), anchor="w")

        action_row = ttk.Frame(self.preview_container)
        action_row.pack(fill="x", pady=(8, 0))
        self.open_file_button = ttk.Button(action_row, text=self._tr("open_file"), command=self.open_selected_file)
        self.open_file_button.pack(side="left")
        self.open_folder_button = ttk.Button(action_row, text=self._tr("open_folder"), command=self.open_selected_folder)
        self.open_folder_button.pack(side="left", padx=(8, 0))
        self.copy_path_button = ttk.Button(action_row, text=self._tr("copy_path"), command=self.copy_selected_path)
        self.copy_path_button.pack(side="left", padx=(8, 0))

        folder_match_frame = ttk.LabelFrame(self.preview_container, text=self._tr("folder_similarity"))
        folder_match_frame.pack(fill="both", expand=True, pady=(12, 0))
        self.folder_match_frame = folder_match_frame
        folder_match_header = ttk.Frame(folder_match_frame)
        folder_match_header.pack(fill="x", padx=8, pady=(8, 4))
        ttk.Label(folder_match_header, textvariable=self.folder_match_summary_var).pack(side="left")

        folder_match_body = ttk.Frame(folder_match_frame)
        folder_match_body.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self.folder_match_tree = ttk.Treeview(
            folder_match_body,
            columns=("ratio", "shared", "left", "right"),
            show="headings",
            height=8,
        )
        self.folder_match_tree.heading("ratio", text=self._tr("match"))
        self.folder_match_tree.heading("shared", text=self._tr("shared_files"))
        self.folder_match_tree.heading("left", text=self._tr("source_a"))
        self.folder_match_tree.heading("right", text=self._tr("source_b"))
        self.folder_match_tree.column("ratio", width=90, anchor="center")
        self.folder_match_tree.column("shared", width=90, anchor="center")
        self.folder_match_tree.column("left", width=280, anchor="w")
        self.folder_match_tree.column("right", width=280, anchor="w")
        folder_match_scrollbar = ttk.Scrollbar(folder_match_body, orient="vertical", command=self.folder_match_tree.yview)
        self.folder_match_tree.configure(yscrollcommand=folder_match_scrollbar.set)
        self.folder_match_tree.pack(side="left", fill="both", expand=True)
        folder_match_scrollbar.pack(side="right", fill="y")
        self.folder_match_tree.bind("<<TreeviewSelect>>", self.on_folder_match_selected)

        folder_match_actions = ttk.Frame(folder_match_frame)
        folder_match_actions.pack(fill="x", padx=8, pady=(0, 8))
        self.delete_folder_button = ttk.Button(
            folder_match_actions,
            text=self._tr("delete_smaller_folder"),
            command=self.delete_selected_folder_match,
            state="disabled",
        )
        self.delete_folder_button.pack(side="left")

        self._set_empty_state()

    def on_language_selected(self, _event: tk.Event | None = None) -> None:
        selection = self.language_combo.get().strip()
        self.lang_var.set("zh" if selection == "中文" else "en")
        self._apply_language()

    def _apply_language(self) -> None:
        self.root.title(self._tr("app_title"))
        if hasattr(self, "controls_frame"):
            self.controls_frame.config(text=self._tr("scan_options"))
        if hasattr(self, "source_a_label"):
            self.source_a_label.config(text=self._tr("source_a"))
        if hasattr(self, "source_b_label"):
            self.source_b_label.config(text=self._tr("source_b"))
        if hasattr(self, "browse_a_button"):
            self.browse_a_button.config(text=self._tr("browse"))
        if hasattr(self, "browse_b_button"):
            self.browse_b_button.config(text=self._tr("browse"))
        if hasattr(self, "start_scan_button"):
            self.start_scan_button.config(text=self._tr("start_scan"))
        if hasattr(self, "images_check"):
            self.images_check.config(text=self._tr("images"))
        if hasattr(self, "videos_check"):
            self.videos_check.config(text=self._tr("videos"))
        if hasattr(self, "documents_check"):
            self.documents_check.config(text=self._tr("documents"))
        if hasattr(self, "minimum_size_label"):
            self.minimum_size_label.config(text=self._tr("minimum_size"))
        if hasattr(self, "export_button"):
            self.export_button.config(text=self._tr("export_html"))
        if hasattr(self, "folder_similarity_label"):
            self.folder_similarity_label.config(text=self._tr("folder_similarity_threshold"))
        if hasattr(self, "minimum_shared_files_label"):
            self.minimum_shared_files_label.config(text=self._tr("minimum_shared_files"))
        if hasattr(self, "groups_frame"):
            self.groups_frame.config(text=self._tr("duplicate_groups"))
        if hasattr(self, "files_frame"):
            self.files_frame.config(text=self._tr("files_in_group"))
        if hasattr(self, "preview_frame"):
            self.preview_frame.config(text=self._tr("preview_and_actions"))
        if hasattr(self, "keep_hint_label"):
            self.keep_hint_label.config(text=self._tr("select_keep_hint"))
        if hasattr(self, "delete_button"):
            self.delete_button.config(text=self._tr("delete_selected_file"))
        if hasattr(self, "preview_title"):
            self.preview_title.config(text=self._tr("preview"))
        if hasattr(self, "open_file_button"):
            self.open_file_button.config(text=self._tr("open_file"))
        if hasattr(self, "open_folder_button"):
            self.open_folder_button.config(text=self._tr("open_folder"))
        if hasattr(self, "copy_path_button"):
            self.copy_path_button.config(text=self._tr("copy_path"))
        if hasattr(self, "folder_match_frame"):
            self.folder_match_frame.config(text=self._tr("folder_similarity"))
        if hasattr(self, "delete_folder_button"):
            self.delete_folder_button.config(text=self._tr("delete_smaller_folder"))
        if hasattr(self, "folder_match_tree"):
            self.folder_match_tree.heading("ratio", text=self._tr("match"))
            self.folder_match_tree.heading("shared", text=self._tr("shared_files"))
            self.folder_match_tree.heading("left", text=self._tr("source_a"))
            self.folder_match_tree.heading("right", text=self._tr("source_b"))
        if hasattr(self, "language_combo"):
            self.language_combo.configure(values=["中文", "English"])
            self.language_combo.current(0 if self._lang() == "zh" else 1)
        if self._selected_group_index is not None and 0 <= self._selected_group_index < len(self._groups):
            group = self._groups[self._selected_group_index]
            keep_path = self._keep_choices.get(self._selected_group_index, group[0])
            self.keep_summary_var.set(self._tr("keep") + f": {keep_path.name}")
        else:
            self.keep_summary_var.set(self._tr("current_keep_not_selected"))
        if self._selected_folder_match_index is not None and 0 <= self._selected_folder_match_index < len(self._folder_matches):
            match = self._folder_matches[self._selected_folder_match_index]
            self.folder_match_summary_var.set(
                self._tr("folder_similarity_ratio_shared", ratio=match.match_ratio, shared=match.shared_files)
            )
        else:
            self.folder_match_summary_var.set(self._tr("folder_similarity_not_selected"))
        if self._scan_result is None:
            self.status_var.set(self._tr("choose_scan_root"))
        if self._groups:
            self._populate_group_list(selected_index=self._selected_group_index)
            if self._selected_group_index is not None:
                self._render_file_rows(self._groups[self._selected_group_index])
        if self._selected_file_path is not None:
            self._render_preview(self._selected_file_path)
        elif self._selected_folder_match_index is not None and 0 <= self._selected_folder_match_index < len(self._folder_matches):
            self.folder_match_tree.selection_set(str(self._selected_folder_match_index))
            self.on_folder_match_selected()
        else:
            self.preview_details.config(text=self._tr("select_file_details"))
            self._set_thumbnail_placeholder(self._tr("preview_hint"))

    def _set_empty_state(self) -> None:
        self.group_list.delete(0, tk.END)
        self._groups = []
        self._selected_group_index = None
        self._selected_file_path = None
        self._selected_folder_match_index = None
        self._keep_choices.clear()
        self._render_file_rows([])
        if hasattr(self, "delete_folder_button"):
            self.delete_folder_button.configure(state="normal")
        self._render_folder_matches([])
        self._set_thumbnail_placeholder()
        self.preview_title.config(text=self._tr("preview"))
        self.preview_details.config(text=self._tr("choose_scan_root"))
        self.keep_summary_var.set(self._tr("current_keep_not_selected"))
        self.folder_match_summary_var.set(self._tr("folder_similarity_not_selected"))
        if hasattr(self, "delete_folder_button"):
            self.delete_folder_button.configure(state="disabled")

    def choose_root_a(self) -> None:
        selected = filedialog.askdirectory(title=self._tr("choose_scan_root"))
        if selected:
            self.scan_root_var.set(selected)

    def choose_root_b(self) -> None:
        selected = filedialog.askdirectory(title=self._tr("choose_second_root"))
        if selected:
            self.scan_root_b_var.set(selected)

    def _collect_roots(self) -> list[Path]:
        roots: list[Path] = []
        first = self.scan_root_var.get().strip()
        second = self.scan_root_b_var.get().strip()
        if first:
            roots.append(Path(first))
        if second and second != first:
            roots.append(Path(second))
        return roots

    def start_scan(self) -> None:
        roots = self._collect_roots()
        if not roots:
            messagebox.showwarning(self._tr("path_required_title"), self._tr("path_required_body"))
            return

        missing = [str(root) for root in roots if not root.exists()]
        if missing:
            messagebox.showerror(self._tr("missing_path_title"), self._tr("missing_path_body", paths="\n".join(missing)))
            return


        media_types = build_media_types(
            images=self.images_var.get(),
            videos=self.videos_var.get(),
            documents=self.documents_var.get(),
        )
        if not media_types:
            messagebox.showwarning(self._tr("choose_file_types_title"), self._tr("choose_file_types_body"))
            return

        try:
            min_size_kb = int(self.min_size_kb_var.get().strip() or "0")
        except ValueError:
            messagebox.showwarning(self._tr("invalid_size_title"), self._tr("invalid_size_body"))
            return

        self._set_scanning_state(self._tr("scanning_start"))
        try:
            folder_similarity_percent = int(self.folder_similarity_var.get().strip() or "0")
        except ValueError:
            messagebox.showwarning(self._tr("invalid_threshold_title"), self._tr("invalid_threshold_ratio_body"))
            return

        try:
            folder_min_shared_files = int(self.folder_similarity_min_files_var.get().strip() or "0")
        except ValueError:
            messagebox.showwarning(self._tr("invalid_threshold_title"), self._tr("invalid_threshold_count_body"))
            return

        folder_similarity_percent = max(0, min(100, folder_similarity_percent))
        folder_min_shared_files = max(1, folder_min_shared_files)
        folder_similarity_threshold = folder_similarity_percent / 100.0

        self._scan_thread = threading.Thread(
            target=self._scan_worker,
            args=(
                roots,
                media_types,
                max(0, min_size_kb) * 1024,
                folder_similarity_threshold,
                folder_min_shared_files,
            ),
            daemon=True,
        )
        self._scan_thread.start()
        self.root.after(100, self._poll_events)

    def _set_scanning_state(self, message: str) -> None:
        self.status_var.set(message)
        self.progress["value"] = 0
        self.progress_label_var.set("0%")
        self.root.config(cursor="watch")

    def _set_idle_state(self, message: str) -> None:
        self.status_var.set(message)
        self.root.config(cursor="")

    def _scan_worker(
        self,
        roots: list[Path],
        media_types: set[str],
        min_size_bytes: int,
        folder_similarity_threshold: float,
        folder_similarity_min_shared_files: int,
    ) -> None:
        def progress_callback(current: int, total: int, stage: str) -> None:
            self._events.put({"type": "progress", "current": current, "total": total, "stage": stage})

        result = analyze_scan(
            roots,
            media_types,
            min_size_bytes=min_size_bytes,
            similarity_threshold=folder_similarity_threshold,
            min_shared_files=folder_similarity_min_shared_files,
            progress_callback=progress_callback,
        )
        self._events.put(
            {
                "type": "done",
                "result": ScanResult(
                    roots=roots,
                    media_types=media_types,
                    min_size_bytes=min_size_bytes,
                    duplicate_groups=result.duplicate_groups,
                    folder_similarity_threshold=folder_similarity_threshold,
                    folder_similarity_min_shared_files=folder_similarity_min_shared_files,
                    folder_matches=result.folder_matches,
                ),
            }
        )

    def _poll_events(self) -> None:
        processed = False
        while True:
            try:
                event = self._events.get_nowait()
            except queue.Empty:
                break
            processed = True
            event_type = event["type"]
            if event_type == "progress":
                self._handle_progress(event["current"], event["total"], event["stage"])
            elif event_type == "done":
                self._handle_scan_done(event["result"])

        if self._scan_thread and self._scan_thread.is_alive():
            self.root.after(100 if processed else 150, self._poll_events)

    def _handle_progress(self, current: int, total: int, stage: str) -> None:
        if total <= 0:
            self.progress["value"] = 0
            self.progress_label_var.set("0%")
            if stage == "hashing":
                self.status_var.set(self._tr("no_images_found"))
            return

        percent = int((current / total) * 100)
        self.progress["value"] = percent
        self.progress_label_var.set(f"{percent}%")
        if current == 0:
            self.status_var.set(self._tr("counted_candidates", total=total))
        elif stage == "hashing":
            self.status_var.set(self._tr("hashing_candidates", current=current, total=total))
        else:
            self.status_var.set(self._tr("scanning", current=current, total=total))

    def _handle_scan_done(self, result: ScanResult) -> None:
        self._scan_result = result
        self._scan_roots = result.roots
        self._set_idle_state(self._tr("scan_complete"))
        self.progress["value"] = 100 if result.duplicate_groups else 0
        self.progress_label_var.set("100%" if result.duplicate_groups else "0%")

        self._load_results(result.duplicate_groups)
        self._load_folder_matches(result.folder_matches)
        report_html = render_report(
            result.duplicate_groups,
            result.roots,
            keep_choices=self._keep_choices,
            folder_matches=result.folder_matches,
            language=self._lang(),
        )
        outputs_dir = Path(__file__).resolve().parents[2] / "outputs" / "duplicate_finder"
        outputs_dir.mkdir(parents=True, exist_ok=True)
        report_path = outputs_dir / "duplicate_media_report.html"
        report_path.write_text(report_html, encoding="utf-8")
        self.status_var.set(self._tr("scan_complete_report_generated", report_path=report_path))
        self.export_button.configure(state="normal")

    def _load_results(self, groups: list[list[Path]]) -> None:
        self._groups = groups
        self._selected_group_index = None
        self._selected_file_path = None
        self._render_file_rows([])
        self.preview_title.config(text=self._tr("preview"))
        self.preview_details.config(text=self._tr("found_groups", count=len(groups)))
        self._populate_group_list(selected_index=0 if groups else None)

    def _load_folder_matches(self, matches: list[FolderMatch]) -> None:
        self._folder_matches = matches
        self._selected_folder_match_index = None
        self._render_folder_matches(matches)
        if hasattr(self, "delete_folder_button"):
            self.delete_folder_button.configure(state="disabled" if not matches else "normal")
        if matches:
            self.folder_match_summary_var.set(self._tr("folder_similarity_groups", count=len(matches)))
        else:
            self.folder_match_summary_var.set(self._tr("folder_similarity_no_results"))

    def _render_folder_matches(self, matches: list[FolderMatch]) -> None:
        if not hasattr(self, "folder_match_tree"):
            return

        for item in self.folder_match_tree.get_children():
            self.folder_match_tree.delete(item)

        if not matches:
            return

        for index, match in enumerate(matches):
            self.folder_match_tree.insert(
                "",
                tk.END,
                iid=str(index),
                values=(
                    f"{match.match_ratio:.0%}",
                    str(match.shared_files),
                    str(match.left_folder),
                    str(match.right_folder),
                ),
            )

    def on_folder_match_selected(self, _event: tk.Event | None = None) -> None:
        selection = self.folder_match_tree.selection()
        if not selection:
            return

        try:
            index = int(selection[0])
        except ValueError:
            return

        if index < 0 or index >= len(self._folder_matches):
            return

        self._selected_folder_match_index = index
        match = self._folder_matches[index]
        self._selected_file_path = None
        self._selected_group_index = None
        self._render_file_rows([])
        self.folder_match_summary_var.set(
            self._tr("folder_similarity_ratio_shared", ratio=match.match_ratio, shared=match.shared_files)
        )
        self.preview_title.config(text=self._tr("folder_similarity"))
        self._set_thumbnail_placeholder(self._tr("folder_similarity_no_thumbnail"))
        details = [
            f"{self._tr('source_a')}: {match.left_folder}",
            f"{self._tr('source_b')}: {match.right_folder}",
            f"{self._tr('delete_candidate')}: {match.delete_candidate}",
            f"{self._tr('source_a')} {self._tr('file_count')}: {match.left_file_count}",
            f"{self._tr('source_b')} {self._tr('file_count')}: {match.right_file_count}",
            f"{self._tr('shared_files')}: {match.shared_files}",
            f"{self._tr('match')}: {match.match_ratio:.0%}",
        ]
        if match.shared_samples:
            details.append(self._tr("shared_file_examples"))
            for left_sample, right_sample in match.shared_samples:
                details.append(f"- {left_sample.name} -> {right_sample.name}")
        self.preview_details.config(text="\n".join(details))

    def on_group_selected(self, _event: tk.Event | None = None) -> None:
        selection = self.group_list.curselection()
        if not selection:
            return

        index = selection[0]
        self._selected_group_index = index
        group = self._groups[index]
        keep_path = self._keep_choices.get(index, group[0])
        self.keep_var.set(str(keep_path))
        self.keep_summary_var.set(self._tr("keep") + f": {keep_path.name}")

        self._render_file_rows(group)
        self._selected_folder_match_index = None
        if self._folder_matches:
            self.folder_match_summary_var.set(self._tr("folder_similarity_groups", count=len(self._folder_matches)))
        self.select_file(keep_path, update_keep=False)

    def _render_file_rows(self, group: list[Path]) -> None:
        for widget in self.file_rows_container.winfo_children():
            widget.destroy()


        if not group:
            placeholder = ttk.Label(
                self.file_rows_container,
                text=self._tr("this_area_shows_files"),
                padding=20,
                justify="center",
            )
            placeholder.pack(fill="x")
            return

        header = ttk.Frame(self.file_rows_container)
        header.pack(fill="x", pady=(0, 6))
        ttk.Label(header, text=self._tr("keep")).grid(row=0, column=0, padx=(4, 8), sticky="w")
        ttk.Label(header, text=self._tr("file_name")).grid(row=0, column=1, padx=4, sticky="w")
        ttk.Label(header, text=self._tr("size")).grid(row=0, column=2, padx=4, sticky="e")
        ttk.Label(header, text=self._tr("path")).grid(row=0, column=3, padx=4, sticky="w")
        header.grid_columnconfigure(3, weight=1)
        for path in group:
            try:
                size_text = _human_size(path.stat().st_size)
            except OSError:
                size_text = self._tr("unreadable")
            source_text = self._source_label_for_path(path)

            row = ttk.Frame(self.file_rows_container, padding=(2, 6))
            row.pack(fill="x", expand=True)
            row.grid_columnconfigure(4, weight=1)

            radio = ttk.Radiobutton(
                row,
                variable=self.keep_var,
                value=str(path),
                command=lambda current=path: self.on_keep_selected(current),
            )
            radio.grid(row=0, column=0, padx=(4, 8), sticky="n")

            name_label = ttk.Label(row, text=path.name)
            name_label.grid(row=0, column=1, padx=4, sticky="w")

            size_label = ttk.Label(row, text=size_text, width=12, anchor="e")
            size_label.grid(row=0, column=2, padx=4, sticky="e")

            source_label = ttk.Label(row, text=source_text, width=10, anchor="center")
            source_label.grid(row=0, column=3, padx=4, sticky="w")

            path_label = ttk.Label(row, text=str(path), wraplength=500, justify="left")
            path_label.grid(row=0, column=4, padx=4, sticky="w")

            for widget in (row, name_label, size_label, source_label, path_label):
                widget.bind("<Button-1>", lambda _event, current=path: self.select_file(current, update_keep=False))

    def select_file(self, path: Path, *, update_keep: bool = True) -> None:
        self._selected_file_path = path
        if update_keep and self._selected_group_index is not None:
            self._keep_choices[self._selected_group_index] = path
            self.keep_var.set(str(path))
            self.keep_summary_var.set(self._tr("keep") + f": {path.name}")

        self._render_preview(path)

    def on_keep_selected(self, path: Path) -> None:
        if self._selected_group_index is None:
            return
        self._keep_choices[self._selected_group_index] = path
        self.keep_summary_var.set(self._tr("keep") + f": {path.name}")
        self.select_file(path, update_keep=False)

    def _render_preview(self, path: Path) -> None:
        suffix = path.suffix.lower()
        try:
            if suffix in {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".heic"}:
                self._render_image_preview(path)
                self.preview_title.config(text=self._tr("image_preview"))
                self.preview_details.config(
                    text="\n".join(
                        [
                            f"{self._tr('file_name')}: {path.name}",
                            f"{self._tr('source')}: {self._source_label_for_path(path)}",
                            f"{self._tr('path')}: {path}",
                            f"{self._tr('size')}: {_human_size(path.stat().st_size)}",
                            self._tr("image_file_directly_previewable"),
                        ]
                    )
                )
            elif suffix in {".mp4", ".mov", ".avi", ".mkv", ".wmv", ".m4v"}:
                self._render_video_preview(path)
            elif suffix in {".pdf", ".docx"}:
                self._set_thumbnail_placeholder(self._tr("document_file_text_info"))
                self.preview_title.config(text=self._tr("document_info"))
                self.preview_details.config(
                    text="\n".join(
                        [
                            f"{self._tr('file_name')}: {path.name}",
                            f"{self._tr('path')}: {path}",
                            f"{self._tr('size')}: {_human_size(path.stat().st_size)}",
                            self._tr("documents_exact_content"),
                        ]
                    )
                )
            else:
                self._set_thumbnail_placeholder(self._tr("preview_not_supported"))
                self.preview_title.config(text=self._tr("file_info"))
                self.preview_details.config(
                    text="\n".join(
                        [
                            f"{self._tr('file_name')}: {path.name}",
                            f"{self._tr('source')}: {self._source_label_for_path(path)}",
                            f"{self._tr('path')}: {path}",
                            f"{self._tr('size')}: {_human_size(path.stat().st_size)}",
                            self._tr("file_type_no_thumbnail"),
                        ]
                    )
                )
        except Exception as exc:  # pragma: no cover - defensive UI fallback
            self._set_thumbnail_placeholder(self._tr("preview_failed"))
            self.preview_title.config(text=self._tr("preview_failed"))
            self.preview_details.config(text=self._tr("unable_to_preview", path=path, reason=exc))

    def _render_image_preview(self, path: Path) -> None:
        image = load_image_thumbnail(path, max_size=(520, 360))
        self._thumbnail_photo = ImageTk.PhotoImage(image)
        self.thumbnail_label.configure(image=self._thumbnail_photo, text="")

    def _render_video_preview(self, path: Path) -> None:
        info = extract_video_info(path)
        self._thumbnail_photo = None
        self.thumbnail_label.configure(image="", text=self._tr("video_file_information_shown_below"))
        self.preview_title.config(text=self._tr("video_info"))
        self.preview_details.config(
            text="\n".join(
                [
                    f"{self._tr('file_name')}: {path.name}",
                    f"{self._tr('source')}: {self._source_label_for_path(path)}",
                    f"{self._tr('path')}: {path}",
                    f"{self._tr('size')}: {_human_size(path.stat().st_size)}",
                    f"{self._tr('resolution')}: {info.width} x {info.height}" if info.width and info.height else self._tr("resolution_unknown"),
                    f"{self._tr('fps')}: {info.fps:.2f}" if info.fps else self._tr("fps_unknown"),
                    f"{self._tr('frame_count')}: {info.frame_count}" if info.frame_count else self._tr("frame_count_unknown"),
                    f"{self._tr('duration')}: {_format_duration(info.duration_seconds)}",
                ]
            )
        )

    def _set_thumbnail_placeholder(self, text: str | None = None) -> None:
        self._thumbnail_photo = None
        self.thumbnail_label.configure(image="", text=text or self._tr("preview_hint"))

    def _source_label_for_path(self, path: Path) -> str:
        if not self._scan_roots:
            return self._tr("source")
        for index, root in enumerate(self._scan_roots, start=1):
            try:
                path.relative_to(root)
            except ValueError:
                continue
            return self._tr("source_n", index=index)
        return self._tr("source")

    def _folder_match_touches_path(self, match: FolderMatch, target: Path) -> bool:
        def _is_same_or_nested(path: Path, ancestor: Path) -> bool:
            try:
                path.resolve().relative_to(ancestor.resolve())
                return True
            except Exception:
                return False

        return (
            _is_same_or_nested(match.left_folder, target)
            or _is_same_or_nested(match.right_folder, target)
            or _is_same_or_nested(target, match.left_folder)
            or _is_same_or_nested(target, match.right_folder)
        )

    def _selected_path(self) -> Path | None:
        return self._selected_file_path

    def open_selected_file(self, _event: tk.Event | None = None) -> None:
        path = self._selected_path()
        if path is None:
            messagebox.showinfo(self._tr("select_a_file_title"), self._tr("click_file_first"))
            return
        _open_path(path)

    def delete_selected_file(self) -> None:
        path = self._selected_path()
        if path is None or self._selected_group_index is None:
            messagebox.showinfo(self._tr("select_a_file_title"), self._tr("click_file_first"))
            return

        group_index = self._selected_group_index

        confirm = messagebox.askyesno(
            self._tr("confirm_delete_title"),
            self._tr("confirm_delete_body", name=path.name, path=path),
        )
        if not confirm:
            return

        try:
            move_to_recycle_bin(path)
        except Exception as exc:
            messagebox.showerror(self._tr("delete_failed_title"), self._tr("delete_failed_body", path=path, reason=exc))
            return

        self._groups, self._keep_choices, _group_removed = prune_groups_after_removal(
            self._groups,
            self._keep_choices,
            group_index,
            path,
        )

        self._selected_file_path = None
        if not self._groups:
            self._set_empty_state()
            self._refresh_results_after_deletion()
            return

        next_index = min(group_index, len(self._groups) - 1) if self._groups else None
        self._populate_group_list(selected_index=next_index)

        self._refresh_results_after_deletion()

    def delete_selected_folder_match(self) -> None:
        if self._selected_folder_match_index is None or not self._folder_matches:
            messagebox.showinfo(self._tr("select_match_title"), self._tr("select_match_body"))
            return

        index = self._selected_folder_match_index
        if index < 0 or index >= len(self._folder_matches):
            messagebox.showinfo(self._tr("select_match_title"), self._tr("select_match_body"))
            return

        match = self._folder_matches[index]
        target = match.delete_candidate

        confirm = messagebox.askyesno(
            self._tr("confirm_folder_delete_title"),
            self._tr("confirm_folder_delete_body", path=target),
        )
        if not confirm:
            return

        try:
            move_to_recycle_bin(target)
        except Exception as exc:
            messagebox.showerror(self._tr("delete_failed_title"), self._tr("delete_folder_failed_body", path=target, reason=exc))
            return

        remaining_matches = [
            folder_match
            for folder_match in self._folder_matches
            if not self._folder_match_touches_path(folder_match, target)
        ]
        self._folder_matches = remaining_matches
        self._selected_folder_match_index = None
        self._render_folder_matches(remaining_matches)
        self.folder_match_summary_var.set(self._tr("folder_similarity_groups", count=len(remaining_matches)) if remaining_matches else self._tr("folder_similarity_no_results"))

        if self._scan_result is not None:
            self._scan_result = ScanResult(
                roots=self._scan_result.roots,
                media_types=self._scan_result.media_types,
                min_size_bytes=self._scan_result.min_size_bytes,
                duplicate_groups=[list(group) for group in self._groups],
                folder_similarity_threshold=self._scan_result.folder_similarity_threshold,
                folder_similarity_min_shared_files=self._scan_result.folder_similarity_min_shared_files,
                folder_matches=remaining_matches,
            )
            report_html = render_report(
                self._groups,
                self._scan_result.roots,
                keep_choices=self._keep_choices,
                folder_matches=remaining_matches,
                language=self._lang(),
            )
            outputs_dir = Path(__file__).resolve().parents[2] / "outputs" / "duplicate_finder"
            outputs_dir.mkdir(parents=True, exist_ok=True)
            report_path = outputs_dir / "duplicate_media_report.html"
            report_path.write_text(report_html, encoding="utf-8")
            self.status_var.set(self._tr("deleted_folder_and_updated_report", report_path=report_path))

    def open_selected_folder(self) -> None:
        path = self._selected_path()
        if path is None:
            messagebox.showinfo(self._tr("select_a_file_title"), self._tr("click_file_first"))
            return
        _open_folder(path)

    def copy_selected_path(self) -> None:
        path = self._selected_path()
        if path is None:
            messagebox.showinfo(self._tr("select_a_file_title"), self._tr("click_file_first"))
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(str(path))
        self.status_var.set(self._tr("copied_path", path=path))

    def export_report(self) -> None:
        if self._scan_result is None:
            messagebox.showinfo(self._tr("no_results_title"), self._tr("no_results_body"))
            return

        outputs_dir = Path(__file__).resolve().parents[2] / "outputs" / "duplicate_finder"
        outputs_dir.mkdir(parents=True, exist_ok=True)
        report_path = outputs_dir / "duplicate_media_report.html"
        report_path.write_text(
            render_report(
                self._scan_result.duplicate_groups,
                self._scan_result.roots,
                keep_choices=self._keep_choices,
                folder_matches=self._scan_result.folder_matches,
                language=self._lang(),
            ),
            encoding="utf-8",
        )
        _open_path(report_path)
        self.status_var.set(self._tr("exported_report", report_path=report_path))

    def _refresh_results_after_deletion(self) -> None:
        if self._scan_result is None:
            return

        self._scan_result = ScanResult(
            roots=self._scan_result.roots,
            media_types=self._scan_result.media_types,
            min_size_bytes=self._scan_result.min_size_bytes,
            duplicate_groups=[list(group) for group in self._groups],
            folder_similarity_threshold=self._scan_result.folder_similarity_threshold,
            folder_similarity_min_shared_files=self._scan_result.folder_similarity_min_shared_files,
            folder_matches=self._scan_result.folder_matches,
        )

        if self._groups:
            self.export_button.configure(state="normal")
            report_html = render_report(
                self._groups,
                self._scan_result.roots,
                keep_choices=self._keep_choices,
                folder_matches=self._scan_result.folder_matches,
                language=self._lang(),
            )
            outputs_dir = Path(__file__).resolve().parents[2] / "outputs" / "duplicate_finder"
            outputs_dir.mkdir(parents=True, exist_ok=True)
            report_path = outputs_dir / "duplicate_media_report.html"
            report_path.write_text(report_html, encoding="utf-8")
            self.status_var.set(self._tr("updated_report", report_path=report_path))
        else:
            self.export_button.configure(state="disabled")
            self.status_var.set(self._tr("no_groups_left"))

    def _populate_group_list(self, selected_index: int | None = None) -> None:
        self.group_list.delete(0, tk.END)
        for index, group in enumerate(self._groups, start=1):
            total_size = group[0].stat().st_size if group else 0
            self.group_list.insert(tk.END, self._tr("group_label", index=index, count=len(group), size=_human_size(total_size)))

        if selected_index is not None and 0 <= selected_index < len(self._groups):
            self.group_list.selection_set(selected_index)
            self.group_list.event_generate("<<ListboxSelect>>")


def run_app() -> None:
    root = tk.Tk()
    DuplicateFinderApp(root)
    root.mainloop()


