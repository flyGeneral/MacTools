"""本地 Web 界面后端（FastAPI）：状态/事件/文件列表 + FTP 客户端操作。

仅绑定 127.0.0.1，不对外暴露；无鉴权（本机自用）。
"""

from __future__ import annotations

import threading
import time
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from mactools.common.net import get_lan_ip
from tools.ftp import client
from tools.ftp.events import EventBus
from tools.ftp.organizer import scan_files
from tools.ftp.server import ServeConfig

STATIC_DIR = Path(__file__).parent / "static"

PROGRESS_EVERY = 2.0  # 客户端任务进度事件的节流间隔（秒）


class WebState:
    def __init__(self, cfg: ServeConfig, bus: EventBus) -> None:
        self.cfg = cfg
        self.bus = bus
        self.started_at = datetime.now().strftime("%H:%M:%S")
        self.job_lock = threading.Lock()
        self.job: Optional[dict] = None  # {"kind": "download"/"upload", "message": str}


# 请求体模型放在模块层：app.py 开启了 postponed annotations，
# 定义在 create_app 内部会让 FastAPI 无法解析注解，把请求体误判成 query 参数。
class FtpConnectReq(BaseModel):
    host: str
    port: int = 21
    user: str = "anonymous"
    password: str = ""
    tls: bool = False


class FtpBrowseReq(FtpConnectReq):
    path: str = "."


class FtpDownloadReq(FtpBrowseReq):
    local_dir: str = "./ftp_pull"


class FtpUploadReq(FtpConnectReq):
    local_path: str
    remote_dir: str = "."


def _target(req: FtpConnectReq) -> client.FtpTarget:
    return client.FtpTarget(
        host=req.host, port=req.port, user=req.user, password=req.password, tls=req.tls
    )


def create_app(state: WebState) -> FastAPI:
    app = FastAPI(title="MacTools FTP", docs_url=None, redoc_url=None)

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/api/status")
    def status() -> dict:
        files = scan_files(state.cfg.root) or []
        counts = {"photo": 0, "video": 0, "other": 0}
        total_bytes = 0
        for f in files:
            counts[f["category"]] += 1
            total_bytes += f["size"]
        return {
            "lan_ip": get_lan_ip(),
            "port": state.cfg.port,
            "user": state.cfg.user,
            "receive_dir": str(state.cfg.root),
            "organize": state.cfg.organize,
            "started_at": state.started_at,
            "counts": counts,
            "total_bytes": total_bytes,
            "job": state.job,
        }

    @app.get("/api/events")
    def events(after: int = 0) -> dict:
        evts = state.bus.after(after)
        last = evts[-1].id if evts else after
        return {"last_id": last, "events": state.bus.to_dicts(evts)}

    @app.get("/api/files")
    def files() -> dict:
        return {"receive_dir": str(state.cfg.root), "files": scan_files(state.cfg.root)}

    # ------------------------------------------------------------ FTP 客户端

    @app.post("/api/ftp/browse")
    def browse(req: FtpBrowseReq) -> dict:
        try:
            entries = client.list_dir(_target(req), req.path or ".")
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        return {"path": req.path, "entries": entries}

    def _run_job(kind: str, fn) -> dict:
        with state.job_lock:
            if state.job and state.job.get("running"):
                raise HTTPException(status_code=409, detail="已有传输任务在运行，请等待完成")
            state.job = {"kind": kind, "running": True, "message": "开始…"}
        thread = threading.Thread(target=fn, daemon=True, name="mactools-ftp-job")
        thread.start()
        return {"started": True}

    @app.post("/api/ftp/download")
    def download(req: FtpDownloadReq) -> dict:
        target = _target(req)

        def progress(done: int, total: int) -> None:
            state.bus.emit("client", message=f"下载中 {done:,}/{total:,} 字节")

        def run() -> None:
            _do_job(state, f"下载 {req.path}", lambda: client.download(
                target, req.path or ".", req.local_dir or "./ftp_pull",
                progress=_throttle(progress), on_event=None,
            ))

        return _run_job("download", run)

    @app.post("/api/ftp/upload")
    def upload(req: FtpUploadReq) -> dict:
        target = _target(req)

        def progress(done: int, total: int) -> None:
            state.bus.emit("client", message=f"上传中 {done:,}/{total:,} 字节")

        def run() -> None:
            _do_job(state, f"上传 {req.local_path}", lambda: client.upload(
                target, req.local_path, req.remote_dir or ".",
                progress=_throttle(progress), on_event=None,
            ))

        return _run_job("upload", run)

    return app


def _throttle(progress_fn) -> object:
    """高频 progress 回调节流后再上报，避免事件刷屏。"""
    last = {"t": 0.0}

    def wrapper(done: int, total: int) -> None:
        now = time.time()
        if now - last["t"] >= PROGRESS_EVERY:
            last["t"] = now
            progress_fn(done, total)

    return wrapper


def _do_job(state: WebState, title: str, fn) -> None:
    state.bus.emit("info", message=f"{title} 开始")
    try:
        fn()
        state.bus.emit("info", message=f"{title} 完成")
    except Exception as exc:
        state.bus.emit("error", message=f"{title} 失败: {exc}")
    finally:
        if state.job:
            state.job["running"] = False
        state.bus.emit("client-done", message=title)
