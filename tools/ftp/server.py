"""FTP 服务端封装（pyftpdlib）：接收索尼 A7C2 等客户端推送的照片/视频。

A7C2 只内置 FTP 客户端（MENU → 网络 → FTP传输），所以"相机传照片到 Mac"
的姿势是：Mac 开服务端 ← 相机主动推送。相机可能同时开 2 个并行连接，
因此放宽了单 IP 并发限制。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Tuple

from pyftpdlib.authorizers import DummyAuthorizer
from pyftpdlib.handlers import FTPHandler
from pyftpdlib.servers import FTPServer

from mactools.common.log import error, info, success
from tools.ftp.events import EventBus
from tools.ftp.organizer import MODE_TYPE_DATE, ORGANIZE_MODES, organize_file, quarantine_incomplete

DEFAULT_USER = "sony"
DEFAULT_PASSWORD = "sony1234"
DEFAULT_PORT = 2121
DEFAULT_PASSIVE_PORTS = (50000, 50100)


@dataclass
class ServeConfig:
    host: str = "0.0.0.0"
    port: int = DEFAULT_PORT
    user: str = DEFAULT_USER
    password: str = DEFAULT_PASSWORD
    root: Path = Path.home() / "Pictures" / "SonyA7C2"
    organize: str = MODE_TYPE_DATE
    web_port: int = 8765
    passive_ports: Tuple[int, int] = DEFAULT_PASSIVE_PORTS

    def __post_init__(self) -> None:
        self.root = Path(self.root).expanduser()
        if self.organize not in ORGANIZE_MODES:
            raise ValueError(f"未知归档模式: {self.organize}")


def make_handler_class(config: ServeConfig, bus: EventBus):
    """构造带归档回调与事件上报的 Handler 类。"""

    class TransferHandler(FTPHandler):
        def on_login(self, username: str) -> None:
            remote_ip = getattr(self, "remote_ip", "未知地址")
            bus.emit("login", message=f"{username} 从 {remote_ip} 登录")
            info(f"[cyan]{remote_ip}[/cyan] 已登录（{username}）")

        def on_disconnect(self) -> None:
            bus.emit("disconnect")

        def on_file_received(self, file: str) -> None:
            received = Path(file)
            try:
                size = received.stat().st_size
                dest = organize_file(received, config.root, config.organize)
            except Exception as exc:  # 归档失败时文件还在原位，不丢数据
                bus.emit("error", filename=Path(file).name, message=str(exc))
                error(f"归档 {received.name} 失败: {exc}")
                return
            bus.emit("received", filename=dest.name, size=size, path=str(dest))
            success(f"收到 {dest.name}（{size:,} 字节 → {dest.parent}）")

        def on_incomplete_file_received(self, file: str) -> None:
            received = Path(file)
            try:
                dest = quarantine_incomplete(received, config.root)
            except Exception as exc:
                bus.emit("error", filename=received.name, message=str(exc))
                return
            bus.emit("incomplete", filename=dest.name, path=str(dest))
            error(f"传输中断的文件已移入 {dest}（相机重传后重传文件正常归档）")

    return TransferHandler


def build_server(config: ServeConfig, bus: EventBus) -> FTPServer:
    config.root.mkdir(parents=True, exist_ok=True)

    authorizer = DummyAuthorizer()
    authorizer.add_user(config.user, config.password, str(config.root), perm="elradfmwMT")

    handler = make_handler_class(config, bus)
    handler.authorizer = authorizer
    handler.banner = "MacTools FTP ready."
    handler.passive_ports = list(range(config.passive_ports[0], config.passive_ports[1] + 1))
    handler.max_cons = 256
    handler.max_cons_per_ip = 16  # A7C2 会同时开两个连接上传

    return FTPServer((config.host, config.port), handler)
