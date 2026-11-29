"""通用 FTP 客户端封装（stdlib ftplib）：列目录 / 下载 / 上传，支持递归。

CLI 与 Web 界面共用这里的方法；progress(done_bytes, total_bytes) 回调由调用方
提供（CLI 画进度条，Web 转成事件）。
"""

from __future__ import annotations

import ftplib
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional

ProgressFn = Callable[[int, int], None]
EventFn = Callable[[str, str, int], None]  # (kind, filename, size)

CHUNK = 256 * 1024


@dataclass
class FtpTarget:
    host: str
    port: int = 21
    user: str = "anonymous"
    password: str = ""
    tls: bool = False


def connect(target: FtpTarget) -> ftplib.FTP:
    if target.tls:
        ftp = ftplib.FTP_TLS(timeout=30)
        ftp.connect(target.host, target.port)
        ftp.auth()
        ftp.login(target.user, target.password or "anonymous@")
        ftp.prot_p()
    else:
        ftp = ftplib.FTP(timeout=30)
        ftp.connect(target.host, target.port)
        ftp.login(target.user, target.password or "anonymous@")
    ftp.set_pasv(True)
    return ftp


# ---------------------------------------------------------------- 列目录


def list_dir(target: FtpTarget, path: str = ".") -> List[Dict]:
    """列出目录内容；MLSD 优先，服务器不支持时回退 NLST+SIZE。"""
    ftp = connect(target)
    try:
        return _list_dir(ftp, path)
    finally:
        try:
            ftp.quit()
        except Exception:
            ftp.close()


def _list_dir(ftp: ftplib.FTP, path: str) -> List[Dict]:
    try:
        entries = []
        for name, facts in ftp.mlsd(path):
            kind = facts.get("type", "")
            if kind in ("cdir", "pdir"):
                continue
            entries.append(
                {
                    "name": name,
                    "is_dir": kind == "dir",
                    "size": int(facts.get("size", 0) or 0),
                    "modify": facts.get("modify", ""),
                }
            )
        return sorted(entries, key=lambda e: (not e["is_dir"], e["name"].lower()))
    except ftplib.error_perm:
        pass

    entries = []
    for raw in ftp.nlst(path):
        name = raw.rsplit("/", 1)[-1]
        if not name or name in (".", ".."):
            continue
        try:
            size: Optional[int] = ftp.size(raw)  # 目录上 SIZE 会报错
        except ftplib.error_perm:
            size = None
        entries.append(
            {"name": name, "is_dir": size is None, "size": size or 0, "modify": ""}
        )
    return sorted(entries, key=lambda e: (not e["is_dir"], e["name"].lower()))


# ---------------------------------------------------------------- 下载


def download(
    target: FtpTarget,
    remote: str,
    local_dir: str,
    progress: Optional[ProgressFn] = None,
    on_event: Optional[EventFn] = None,
) -> List[str]:
    """下载远端文件或目录（目录递归），返回已完成的本地文件路径列表。"""
    out: List[str] = []
    ftp = connect(target)
    try:
        _download(ftp, remote, Path(local_dir).expanduser(), out, progress, on_event)
    finally:
        try:
            ftp.quit()
        except Exception:
            ftp.close()
    return out


def _is_dir(ftp: ftplib.FTP, path: str) -> bool:
    cwd = ftp.pwd()
    try:
        ftp.cwd(path)
        ftp.cwd(cwd)
        return True
    except ftplib.error_perm:
        return False


def _download(
    ftp: ftplib.FTP,
    remote: str,
    local_dir: Path,
    out: List[str],
    progress: Optional[ProgressFn],
    on_event: Optional[EventFn],
) -> None:
    name = remote.rstrip("/").rsplit("/", 1)[-1] or "/"
    if _is_dir(ftp, remote):
        dest = local_dir / name
        dest.mkdir(parents=True, exist_ok=True)
        for entry_name, _facts in _mlsd_entries(ftp, remote):
            _download(ftp, _join(remote, entry_name), dest, out, progress, on_event)
        if on_event:
            on_event("dir-done", name, 0)
        return

    dest = local_dir / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        total = ftp.size(remote) or 0
    except ftplib.error_perm:
        total = 0

    tmp = dest.with_name(dest.name + ".part")
    done = 0
    with open(tmp, "wb") as fh:

        def sink(data: bytes) -> None:
            nonlocal done
            fh.write(data)
            done += len(data)
            if progress:
                progress(done, total)

        ftp.retrbinary(f"RETR {remote}", sink, blocksize=CHUNK)
    tmp.rename(dest)
    out.append(str(dest))
    if on_event:
        on_event("download", dest.name, done)


def _mlsd_entries(ftp: ftplib.FTP, path: str) -> List[tuple]:
    try:
        return [
            (n, f)
            for n, f in ftp.mlsd(path)
            if f.get("type") not in ("cdir", "pdir")
        ]
    except ftplib.error_perm:
        return []


def _join(base: str, name: str) -> str:
    return f"{base.rstrip('/')}/{name}"


# ---------------------------------------------------------------- 上传


def upload(
    target: FtpTarget,
    local_path: str,
    remote_dir: str = ".",
    progress: Optional[ProgressFn] = None,
    on_event: Optional[EventFn] = None,
) -> List[str]:
    """上传本地文件或目录（目录递归），返回已完成的上传条目名。"""
    done: List[str] = []
    ftp = connect(target)
    try:
        _upload(ftp, Path(local_path).expanduser(), remote_dir or ".", done, progress, on_event)
    finally:
        try:
            ftp.quit()
        except Exception:
            ftp.close()
    return done


def _upload(
    ftp: ftplib.FTP,
    local: Path,
    remote_dir: str,
    done: List[str],
    progress: Optional[ProgressFn],
    on_event: Optional[EventFn],
) -> None:
    if not local.exists():
        raise FileNotFoundError(f"本地路径不存在: {local}")

    if local.is_dir():
        dest = _join(remote_dir, local.name)
        _mkdirs(ftp, dest)
        for child in sorted(local.iterdir()):
            _upload(ftp, child, dest, done, progress, on_event)
        if on_event:
            on_event("dir-done", local.name, 0)
        return

    total = local.stat().st_size
    sent = 0
    with open(local, "rb") as fh:

        def report(block: bytes) -> None:
            nonlocal sent
            sent += len(block)
            if progress:
                progress(sent, total)

        ftp.storbinary(f"STOR {_join(remote_dir, local.name)}", fh, blocksize=CHUNK, callback=report)
    done.append(local.name)
    if on_event:
        on_event("upload", local.name, total)


def _mkdirs(ftp: ftplib.FTP, path: str) -> None:
    """逐级创建远端目录（已存在则跳过），最后回到起始目录。"""
    start = ftp.pwd()
    if not path.startswith("/"):
        path = _join(start, path)
    current = ""
    for part in [p for p in path.split("/") if p]:
        current = f"{current}/{part}"
        try:
            ftp.cwd(current)
        except ftplib.error_perm:
            ftp.mkd(current)
            ftp.cwd(current)
    ftp.cwd(start)
