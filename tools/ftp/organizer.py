"""接收文件归档：按扩展名分类（照片/视频/其他），按模式落盘。"""

from __future__ import annotations

import datetime
import shutil
from pathlib import Path
from typing import Optional

PHOTO_EXTS = {".jpg", ".jpeg", ".arw", ".heif", ".hif", ".dng", ".png", ".tif", ".tiff"}
VIDEO_EXTS = {".mp4", ".mov", ".mts", ".m2ts", ".avi", ".mkv"}

CATEGORY_PHOTO = "photo"
CATEGORY_VIDEO = "video"
CATEGORY_OTHER = "other"

CATEGORY_DIRS = {
    CATEGORY_PHOTO: "photos",
    CATEGORY_VIDEO: "videos",
    CATEGORY_OTHER: "others",
}

MODE_FLAT = "flat"          # 全部放接收目录根
MODE_TYPE = "type"          # photos/ videos/ others/
MODE_TYPE_DATE = "type-date"  # photos/2026-11-29/ videos/2026-11-29/

ORGANIZE_MODES = (MODE_FLAT, MODE_TYPE, MODE_TYPE_DATE)


def classify(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in PHOTO_EXTS:
        return CATEGORY_PHOTO
    if ext in VIDEO_EXTS:
        return CATEGORY_VIDEO
    return CATEGORY_OTHER


def unique_path(dest: Path) -> Path:
    """目标已存在时按 DSC00001_1.jpg 风格追加序号，避免覆盖。"""
    if not dest.exists():
        return dest
    stem, suffix = dest.stem, dest.suffix
    for i in range(1, 1000):
        candidate = dest.with_name(f"{stem}_{i}{suffix}")
        if not candidate.exists():
            return candidate
    raise RuntimeError(f"无法为 {dest} 生成不重复的文件名")


def organize_file(received: Path, root: Path, mode: str) -> Path:
    """把收到的文件移动到归档位置，返回最终路径。文件时间取接收时刻。"""
    category = classify(received)
    if mode == MODE_FLAT:
        dest_dir = root
    elif mode == MODE_TYPE:
        dest_dir = root / CATEGORY_DIRS[category]
    elif mode == MODE_TYPE_DATE:
        today = datetime.date.today().isoformat()
        dest_dir = root / CATEGORY_DIRS[category] / today
    else:
        raise ValueError(f"未知归档模式: {mode}")

    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = unique_path(dest_dir / received.name)
    shutil.move(str(received), str(dest))
    return dest


def quarantine_incomplete(received: Path, root: Path) -> Path:
    """传输中断的半截文件移入 .partial/ 保存，不丢弃。"""
    partial_dir = root / ".partial"
    partial_dir.mkdir(parents=True, exist_ok=True)
    dest = unique_path(partial_dir / received.name)
    shutil.move(str(received), str(dest))
    return dest


def scan_files(root: Path, limit: int = 500) -> Optional[list]:
    """扫描接收目录，返回最新的文件列表（供 Web UI 展示）。"""
    if not root.exists():
        return []
    entries = [p for p in root.rglob("*") if p.is_file() and ".partial" not in p.parts]
    entries.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    result = []
    for p in entries[:limit]:
        stat = p.stat()
        result.append(
            {
                "name": p.name,
                "rel_path": str(p.relative_to(root)),
                "category": classify(p),
                "size": stat.st_size,
                "mtime": datetime.datetime.fromtimestamp(stat.st_mtime).strftime("%m-%d %H:%M:%S"),
            }
        )
    return result
