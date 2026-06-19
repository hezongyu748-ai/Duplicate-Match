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
from scanner import build_media_types, scan_duplicates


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
        return "未知"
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


class DuplicateFinderApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Duplicate Match")
        self.root.geometry("1380x860")
        self.root.minsize(1160, 720)

        self.scan_root_var = tk.StringVar()
        self.scan_root_b_var = tk.StringVar()
        self.images_var = tk.BooleanVar(value=True)
        self.videos_var = tk.BooleanVar(value=True)
        self.documents_var = tk.BooleanVar(value=True)
        self.min_size_kb_var = tk.StringVar(value="500")
        self.status_var = tk.StringVar(value="请选择一个磁盘根目录或文件夹开始扫描。")
        self.progress_label_var = tk.StringVar(value="0%")
        self.keep_var = tk.StringVar()
        self.keep_summary_var = tk.StringVar(value="当前保留：未选择")

        self._events: queue.Queue[dict] = queue.Queue()
        self._scan_thread: threading.Thread | None = None
        self._scan_result: ScanResult | None = None
        self._groups: list[list[Path]] = []
        self._selected_group_index: int | None = None
        self._selected_file_path: Path | None = None
        self._keep_choices: dict[int, Path] = {}
        self._scan_roots: list[Path] = []
        self._thumbnail_photo: ImageTk.PhotoImage | None = None

        self._build_ui()

    def _build_ui(self) -> None:
        outer = ttk.Frame(self.root, padding=12)
        outer.pack(fill="both", expand=True)

        controls = ttk.LabelFrame(outer, text="扫描条件", padding=12)
        controls.pack(fill="x")

        path_row = ttk.Frame(controls)
        path_row.pack(fill="x")
        ttk.Label(path_row, text="来源A").pack(side="left", padx=(0, 6))
        ttk.Entry(path_row, textvariable=self.scan_root_var).pack(side="left", fill="x", expand=True)
        ttk.Button(path_row, text="浏览...", command=self.choose_root_a).pack(side="left", padx=(8, 0))

        path_row_b = ttk.Frame(controls)
        path_row_b.pack(fill="x", pady=(8, 0))
        ttk.Label(path_row_b, text="来源B").pack(side="left", padx=(0, 6))
        ttk.Entry(path_row_b, textvariable=self.scan_root_b_var).pack(side="left", fill="x", expand=True)
        ttk.Button(path_row_b, text="浏览...", command=self.choose_root_b).pack(side="left", padx=(8, 0))
        ttk.Button(path_row_b, text="开始扫描", command=self.start_scan).pack(side="left", padx=(8, 0))

        filter_row = ttk.Frame(controls)
        filter_row.pack(fill="x", pady=(10, 0))
        ttk.Checkbutton(filter_row, text="图片", variable=self.images_var).pack(side="left")
        ttk.Checkbutton(filter_row, text="视频", variable=self.videos_var).pack(side="left", padx=(12, 0))
        ttk.Checkbutton(filter_row, text="文档(PDF/DOCX)", variable=self.documents_var).pack(side="left", padx=(12, 0))

        ttk.Label(filter_row, text="最小大小(KB)").pack(side="left", padx=(24, 6))
        self.min_size_spin = tk.Spinbox(
            filter_row,
            from_=0,
            to=10_000_000,
            width=10,
            textvariable=self.min_size_kb_var,
            justify="right",
        )
        self.min_size_spin.pack(side="left")

        self.export_button = ttk.Button(filter_row, text="导出 HTML", command=self.export_report, state="disabled")
        self.export_button.pack(side="right")

        status_row = ttk.Frame(controls)
        status_row.pack(fill="x", pady=(10, 0))
        self.progress = ttk.Progressbar(status_row, mode="determinate", maximum=100)
        self.progress.pack(side="left", fill="x", expand=True)
        ttk.Label(status_row, textvariable=self.progress_label_var, width=6, anchor="e").pack(side="left", padx=(8, 0))
        ttk.Label(status_row, textvariable=self.status_var).pack(side="left", padx=(12, 0))

        body = ttk.Panedwindow(outer, orient=tk.HORIZONTAL)
        body.pack(fill="both", expand=True, pady=(12, 0))

        groups_frame = ttk.Labelframe(body, text="重复组")
        files_frame = ttk.Labelframe(body, text="组内文件")
        preview_frame = ttk.Labelframe(body, text="预览与操作")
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
        ttk.Label(file_header, text="勾选“保留”后，其他同组文件仍可继续查看对比。").pack(side="left")
        ttk.Label(file_header, textvariable=self.keep_summary_var).pack(side="right")

        self.files_scroll = ScrollableFrame(files_frame)
        self.files_scroll.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self.file_rows_container = self.files_scroll.inner

        file_actions = ttk.Frame(files_frame)
        file_actions.pack(fill="x", padx=8, pady=(0, 8))
        self.delete_button = ttk.Button(file_actions, text="删除选中项", command=self.delete_selected_file)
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
            text="选择图片可查看缩略图\n选择视频可查看信息",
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

        self.preview_title = ttk.Label(self.preview_right, text="预览信息", font=("", 11, "bold"))
        self.preview_title.pack(anchor="w")

        self.preview_details = ttk.Label(
            self.preview_right,
            text="选择一个文件后，这里会显示文件名、大小、路径以及视频信息。",
            justify="left",
            wraplength=420,
        )
        self.preview_details.pack(fill="x", expand=False, pady=(8, 12), anchor="w")

        action_row = ttk.Frame(self.preview_container)
        action_row.pack(fill="x", pady=(8, 0))
        ttk.Button(action_row, text="打开文件", command=self.open_selected_file).pack(side="left")
        ttk.Button(action_row, text="打开所在文件夹", command=self.open_selected_folder).pack(side="left", padx=(8, 0))
        ttk.Button(action_row, text="复制路径", command=self.copy_selected_path).pack(side="left", padx=(8, 0))

        self._set_empty_state()

    def _set_empty_state(self) -> None:
        self.group_list.delete(0, tk.END)
        self._groups = []
        self._selected_group_index = None
        self._selected_file_path = None
        self._keep_choices.clear()
        self._render_file_rows([])
        self._set_thumbnail_placeholder()
        self.preview_title.config(text="预览信息")
        self.preview_details.config(text="选择一个扫描路径，然后点击“开始扫描”。")
        self.keep_summary_var.set("当前保留：未选择")

    def choose_root_a(self) -> None:
        selected = filedialog.askdirectory(title="选择要扫描的磁盘根目录或文件夹")
        if selected:
            self.scan_root_var.set(selected)

    def choose_root_b(self) -> None:
        selected = filedialog.askdirectory(title="选择第二个磁盘根目录或文件夹")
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
            messagebox.showwarning("需要路径", "请先选择至少一个磁盘根目录或文件夹。")
            return

        missing = [str(root) for root in roots if not root.exists()]
        if missing:
            messagebox.showerror("路径不存在", "找不到这些路径：\n" + "\n".join(missing))
            return

        media_types = build_media_types(
            images=self.images_var.get(),
            videos=self.videos_var.get(),
            documents=self.documents_var.get(),
        )
        if not media_types:
            messagebox.showwarning("请选择类型", "至少要勾选图片、视频或文档中的一种。")
            return

        try:
            min_size_kb = int(self.min_size_kb_var.get().strip() or "0")
        except ValueError:
            messagebox.showwarning("最小大小无效", "最小大小必须是数字，单位是 KB。")
            return

        self._set_scanning_state("正在扫描并统计候选文件...")
        self._scan_thread = threading.Thread(
            target=self._scan_worker,
            args=(roots, media_types, max(0, min_size_kb) * 1024),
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

    def _scan_worker(self, roots: list[Path], media_types: set[str], min_size_bytes: int) -> None:
        def progress_callback(current: int, total: int, stage: str) -> None:
            self._events.put({"type": "progress", "current": current, "total": total, "stage": stage})

        duplicate_groups = scan_duplicates(
            roots,
            media_types,
            min_size_bytes=min_size_bytes,
            progress_callback=progress_callback,
        )
        self._events.put(
            {
                "type": "done",
                "result": ScanResult(
                    roots=roots,
                    media_types=media_types,
                    min_size_bytes=min_size_bytes,
                    duplicate_groups=duplicate_groups,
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
                self.status_var.set("没有找到可扫描的图片或视频。")
            return

        percent = int((current / total) * 100)
        self.progress["value"] = percent
        self.progress_label_var.set(f"{percent}%")
        if current == 0:
            self.status_var.set(f"已统计到 {total} 个候选文件，开始校验重复内容。")
        elif stage == "hashing":
            self.status_var.set(f"正在校验候选文件：{current}/{total}")
        else:
            self.status_var.set(f"正在扫描：{current}/{total}")

    def _handle_scan_done(self, result: ScanResult) -> None:
        self._scan_result = result
        self._scan_roots = result.roots
        self._set_idle_state("扫描完成。")
        self.progress["value"] = 100 if result.duplicate_groups else 0
        self.progress_label_var.set("100%" if result.duplicate_groups else "0%")

        self._load_results(result.duplicate_groups)
        report_html = render_report(result.duplicate_groups, result.roots, keep_choices=self._keep_choices)
        outputs_dir = Path(__file__).resolve().parents[2] / "outputs" / "duplicate_finder"
        outputs_dir.mkdir(parents=True, exist_ok=True)
        report_path = outputs_dir / "duplicate_media_report.html"
        report_path.write_text(report_html, encoding="utf-8")
        self.status_var.set(f"扫描完成，已生成报告：{report_path}")
        self.export_button.configure(state="normal")

    def _load_results(self, groups: list[list[Path]]) -> None:
        self._groups = groups
        self._selected_group_index = None
        self._selected_file_path = None
        self._render_file_rows([])
        self.preview_title.config(text="预览信息")
        self.preview_details.config(text=f"找到 {len(groups)} 个重复组。点击左侧某一组查看文件。")
        self._set_thumbnail_placeholder()
        self._populate_group_list(selected_index=0 if groups else None)

    def on_group_selected(self, _event: tk.Event | None = None) -> None:
        selection = self.group_list.curselection()
        if not selection:
            return

        index = selection[0]
        self._selected_group_index = index
        group = self._groups[index]
        keep_path = self._keep_choices.get(index, group[0])
        self.keep_var.set(str(keep_path))
        self.keep_summary_var.set(f"当前保留：{keep_path.name}")

        self._render_file_rows(group)
        self.select_file(keep_path, update_keep=False)

    def _render_file_rows(self, group: list[Path]) -> None:
        for widget in self.file_rows_container.winfo_children():
            widget.destroy()

        if not group:
            placeholder = ttk.Label(
                self.file_rows_container,
                text="这里会显示当前重复组内的文件，并可直接勾选保留哪一份。",
                padding=20,
                justify="center",
            )
            placeholder.pack(fill="x")
            return

        header = ttk.Frame(self.file_rows_container)
        header.pack(fill="x", pady=(0, 6))
        ttk.Label(header, text="保留").grid(row=0, column=0, padx=(4, 8), sticky="w")
        ttk.Label(header, text="文件名").grid(row=0, column=1, padx=4, sticky="w")
        ttk.Label(header, text="大小").grid(row=0, column=2, padx=4, sticky="e")
        ttk.Label(header, text="路径").grid(row=0, column=3, padx=4, sticky="w")
        header.grid_columnconfigure(3, weight=1)

        for path in group:
            try:
                size_text = _human_size(path.stat().st_size)
            except OSError:
                size_text = "无法读取"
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
            self.keep_summary_var.set(f"当前保留：{path.name}")

        self._render_preview(path)

    def on_keep_selected(self, path: Path) -> None:
        if self._selected_group_index is None:
            return
        self._keep_choices[self._selected_group_index] = path
        self.keep_summary_var.set(f"当前保留：{path.name}")
        self.select_file(path, update_keep=False)

    def _render_preview(self, path: Path) -> None:
        suffix = path.suffix.lower()
        try:
            if suffix in {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".heic"}:
                self._render_image_preview(path)
                self.preview_title.config(text="图片预览")
                self.preview_details.config(
                    text="\n".join(
                        [
                            f"文件名：{path.name}",
                            f"来源：{self._source_label_for_path(path)}",
                            f"完整路径：{path}",
                            f"大小：{_human_size(path.stat().st_size)}",
                            "说明：这是一张可直接预览的图片文件。",
                        ]
                    )
                )
            elif suffix in {".mp4", ".mov", ".avi", ".mkv", ".wmv", ".m4v"}:
                self._render_video_preview(path)
            elif suffix in {".pdf", ".docx"}:
                self._set_thumbnail_placeholder("文档文件\n（显示文本信息）")
                self.preview_title.config(text="文档信息")
                self.preview_details.config(
                    text="\n".join(
                        [
                            f"文件名：{path.name}",
                            f"完整路径：{path}",
                            f"大小：{_human_size(path.stat().st_size)}",
                            "说明：PDF 和 DOCX 按字节完全一致来查重。",
                        ]
                    )
                )
            else:
                self._set_thumbnail_placeholder("不支持预览此类型")
                self.preview_title.config(text="文件信息")
                self.preview_details.config(
                    text="\n".join(
                        [
                            f"文件名：{path.name}",
                            f"来源：{self._source_label_for_path(path)}",
                            f"完整路径：{path}",
                            f"大小：{_human_size(path.stat().st_size)}",
                            "说明：当前仅对图片显示缩略图，对视频和文档显示信息。",
                        ]
                    )
                )
        except Exception as exc:  # pragma: no cover - defensive UI fallback
            self._set_thumbnail_placeholder("预览失败")
            self.preview_title.config(text="预览失败")
            self.preview_details.config(text=f"无法预览这个文件：\n{path}\n\n原因：{exc}")

    def _render_image_preview(self, path: Path) -> None:
        image = load_image_thumbnail(path, max_size=(520, 360))
        self._thumbnail_photo = ImageTk.PhotoImage(image)
        self.thumbnail_label.configure(image=self._thumbnail_photo, text="")

    def _render_video_preview(self, path: Path) -> None:
        info = extract_video_info(path)
        self._thumbnail_photo = None
        self.thumbnail_label.configure(image="", text="视频文件\n（显示信息）")
        self.preview_title.config(text="视频信息")
        self.preview_details.config(
            text="\n".join(
                [
                    f"文件名：{path.name}",
                    f"来源：{self._source_label_for_path(path)}",
                    f"完整路径：{path}",
                    f"大小：{_human_size(path.stat().st_size)}",
                    f"分辨率：{info.width} x {info.height}" if info.width and info.height else "分辨率：未知",
                    f"帧率：{info.fps:.2f} fps" if info.fps else "帧率：未知",
                    f"总帧数：{info.frame_count}" if info.frame_count else "总帧数：未知",
                    f"时长：{_format_duration(info.duration_seconds)}",
                ]
            )
        )

    def _set_thumbnail_placeholder(self, text: str = "选择图片可查看缩略图\n选择视频可查看信息") -> None:
        self._thumbnail_photo = None
        self.thumbnail_label.configure(image="", text=text)

    def _source_label_for_path(self, path: Path) -> str:
        if not self._scan_roots:
            return "来源"
        for index, root in enumerate(self._scan_roots, start=1):
            try:
                path.relative_to(root)
            except ValueError:
                continue
            return f"来源{index}"
        return "来源"

    def _selected_path(self) -> Path | None:
        return self._selected_file_path

    def open_selected_file(self, _event: tk.Event | None = None) -> None:
        path = self._selected_path()
        if path is None:
            messagebox.showinfo("请选择文件", "先点选一个文件再打开。")
            return
        _open_path(path)

    def delete_selected_file(self) -> None:
        path = self._selected_path()
        if path is None or self._selected_group_index is None:
            messagebox.showinfo("请选择文件", "先点选一个文件再删除。")
            return

        group_index = self._selected_group_index

        confirm = messagebox.askyesno(
            "确认删除",
            f"确定要把这个文件放进回收站吗？\n\n{path.name}\n{path}",
        )
        if not confirm:
            return

        try:
            move_to_recycle_bin(path)
        except Exception as exc:
            messagebox.showerror("删除失败", f"没能把文件放进回收站。\n\n{path}\n\n原因：{exc}")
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

    def open_selected_folder(self) -> None:
        path = self._selected_path()
        if path is None:
            messagebox.showinfo("请选择文件", "先点选一个文件再打开所在文件夹。")
            return
        _open_folder(path)

    def copy_selected_path(self) -> None:
        path = self._selected_path()
        if path is None:
            messagebox.showinfo("请选择文件", "先点选一个文件再复制路径。")
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(str(path))
        self.status_var.set(f"已复制路径：{path}")

    def export_report(self) -> None:
        if self._scan_result is None:
            messagebox.showinfo("没有结果", "请先扫描一次，再导出报告。")
            return

        outputs_dir = Path(__file__).resolve().parents[2] / "outputs" / "duplicate_finder"
        outputs_dir.mkdir(parents=True, exist_ok=True)
        report_path = outputs_dir / "duplicate_media_report.html"
        report_path.write_text(
            render_report(
                self._scan_result.duplicate_groups,
                self._scan_result.roots,
                keep_choices=self._keep_choices,
            ),
            encoding="utf-8",
        )
        _open_path(report_path)
        self.status_var.set(f"已导出报告：{report_path}")

    def _refresh_results_after_deletion(self) -> None:
        if self._scan_result is None:
            return

        self._scan_result = ScanResult(
            roots=self._scan_result.roots,
            media_types=self._scan_result.media_types,
            min_size_bytes=self._scan_result.min_size_bytes,
            duplicate_groups=[list(group) for group in self._groups],
        )

        if self._groups:
            self.export_button.configure(state="normal")
            report_html = render_report(self._groups, self._scan_result.roots, keep_choices=self._keep_choices)
            outputs_dir = Path(__file__).resolve().parents[2] / "outputs" / "duplicate_finder"
            outputs_dir.mkdir(parents=True, exist_ok=True)
            report_path = outputs_dir / "duplicate_media_report.html"
            report_path.write_text(report_html, encoding="utf-8")
            self.status_var.set(f"已更新报告：{report_path}")
        else:
            self.export_button.configure(state="disabled")
            self.status_var.set("当前没有重复组了。")

    def _populate_group_list(self, selected_index: int | None = None) -> None:
        self.group_list.delete(0, tk.END)
        for index, group in enumerate(self._groups, start=1):
            total_size = group[0].stat().st_size if group else 0
            self.group_list.insert(tk.END, f"第 {index} 组 | {len(group)} 个文件 | {_human_size(total_size)}")

        if selected_index is not None and 0 <= selected_index < len(self._groups):
            self.group_list.selection_set(selected_index)
            self.group_list.event_generate("<<ListboxSelect>>")


def run_app() -> None:
    root = tk.Tk()
    DuplicateFinderApp(root)
    root.mainloop()
