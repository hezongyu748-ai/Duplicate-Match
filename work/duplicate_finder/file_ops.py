from __future__ import annotations

import os
from pathlib import Path
from typing import Callable


def move_to_recycle_bin(
    path: Path,
    delete_impl: Callable[[Path], None] | None = None,
) -> None:
    if delete_impl is not None:
        delete_impl(path)
        return

    if os.name != "nt":
        raise OSError("Recycle bin deletion is only supported on Windows.")

    import ctypes
    from ctypes import wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [
            ("hwnd", wintypes.HWND),
            ("wFunc", wintypes.UINT),
            ("pFrom", wintypes.LPCWSTR),
            ("pTo", wintypes.LPCWSTR),
            ("fFlags", wintypes.UINT),
            ("fAnyOperationsAborted", wintypes.BOOL),
            ("hNameMappings", wintypes.LPVOID),
            ("lpszProgressTitle", wintypes.LPCWSTR),
        ]

    FO_DELETE = 3
    FOF_ALLOWUNDO = 0x0040
    FOF_NOCONFIRMATION = 0x0010
    FOF_NOERRORUI = 0x0400
    FOF_SILENT = 0x0004

    from_path = str(path) + "\0\0"
    op = SHFILEOPSTRUCTW()
    op.hwnd = None
    op.wFunc = FO_DELETE
    op.pFrom = from_path
    op.pTo = None
    op.fFlags = FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_NOERRORUI | FOF_SILENT
    op.fAnyOperationsAborted = False
    op.hNameMappings = None
    op.lpszProgressTitle = None

    result = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    if result != 0:
        raise OSError(f"Failed to send {path} to recycle bin. Error code: {result}")


def prune_groups_after_removal(
    groups: list[list[Path]],
    keep_choices: dict[int, Path],
    group_index: int,
    removed_path: Path,
) -> tuple[list[list[Path]], dict[int, Path], bool]:
    updated_groups = [list(group) for group in groups]
    if group_index < 0 or group_index >= len(updated_groups):
        return updated_groups, dict(keep_choices), False

    group = [path for path in updated_groups[group_index] if path != removed_path]
    group_removed = len(group) < 2

    if group_removed:
        del updated_groups[group_index]
    else:
        updated_groups[group_index] = group

    updated_keep_choices: dict[int, Path] = {}
    for old_index, keep_path in keep_choices.items():
        if old_index < group_index:
            updated_keep_choices[old_index] = keep_path
            continue
        if old_index > group_index:
            updated_keep_choices[old_index - (1 if group_removed else 0)] = keep_path
            continue

        if group_removed:
            continue

        updated_keep_choices[old_index] = keep_path if keep_path in group else group[0]

    return updated_groups, updated_keep_choices, group_removed

