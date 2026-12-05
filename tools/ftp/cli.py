"""ftp 工具 CLI：serve（接收相机推送）/ ls / pull / push（通用客户端）。

A7C2 上没有 FTP 服务端，所以"从相机拿文件"必须反过来：Mac 跑 serve，
相机端 FTP 传输功能往 Mac 推。相机端菜单配置见 tools/ftp/README.md。
"""

from __future__ import annotations

import argparse
import getpass
import threading
from typing import List, Optional

from mactools.common import config as config_mod
from mactools.common.log import console, error, info, success, warn
from mactools.common.net import get_lan_ip
from tools.ftp import client
from tools.ftp.events import EventBus
from tools.ftp.organizer import ORGANIZE_MODES
from tools.ftp.server import (
    DEFAULT_PASSWORD,
    DEFAULT_PORT,
    DEFAULT_USER,
    ServeConfig,
    build_server,
)

TOOL_NAME = "ftp"

DESCRIPTION = "FTP 传输：索尼 A7C2 无线接收（服务端）+ 通用 FTP 客户端"


# ---------------------------------------------------------------- serve


def build_parser() -> argparse.ArgumentParser:
    """本工具自己的参数解析器；启动器把 `mactools ftp ...` 的其余参数原样交过来。"""
    parser = argparse.ArgumentParser(prog="mactools ftp", description=DESCRIPTION)
    sub = parser.add_subparsers(dest="cmd", metavar="<cmd>", required=True)

    serve = sub.add_parser("serve", help="启动 FTP 接收服务端（默认同时开本地 Web 界面）")
    serve.add_argument("--host", help="监听地址，默认 0.0.0.0（所有网卡）")
    serve.add_argument("--port", type=int, help="FTP 端口，默认 2121")
    serve.add_argument("--user", help=f"FTP 账号，默认 {DEFAULT_USER}")
    serve.add_argument("--password", help=f"FTP 密码，默认 {DEFAULT_PASSWORD}")
    serve.add_argument("--dir", help="接收目录，默认 ~/Pictures/SonyA7C2")
    serve.add_argument("--organize", choices=ORGANIZE_MODES, help="归档模式，默认 type-date")
    serve.add_argument("--web", action=argparse.BooleanOptionalAction, default=True,
                       help="是否启动本地 Web 界面（默认开）")
    serve.add_argument("--web-port", type=int, help="Web 界面端口，默认 8765")
    serve.add_argument("--save", action="store_true", help="把当前参数保存为默认配置")

    ls = sub.add_parser("ls", help="列出远端 FTP 目录")
    ls.add_argument("host")
    ls.add_argument("path", nargs="?", default=".", help="远端路径，默认根目录")
    _add_client_args(ls)

    pull = sub.add_parser("pull", help="从远端 FTP 下载文件/目录（目录递归）")
    pull.add_argument("host")
    pull.add_argument("remote", nargs="?", default=".", help="远端路径，默认整个根目录")
    pull.add_argument("-o", "--output", default="./ftp_pull", help="本地输出目录，默认 ./ftp_pull")
    _add_client_args(pull)

    push = sub.add_parser("push", help="上传本地文件/目录到远端 FTP（目录递归）")
    push.add_argument("host")
    push.add_argument("local", help="本地文件或目录")
    push.add_argument("remote", nargs="?", default=".", help="远端目标目录，默认根目录")
    _add_client_args(push)
    return parser


def _add_client_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--port", type=int, default=21, help="远端 FTP 端口，默认 21")
    parser.add_argument("-u", "--user", default="anonymous", help="账号，默认 anonymous")
    parser.add_argument("-p", "--password", default="", help="密码（不填则交互输入）")
    parser.add_argument("--tls", action="store_true", help="使用 FTPS（FTPS over TLS）")


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    handlers = {"serve": _cmd_serve, "ls": _cmd_ls, "pull": _cmd_pull, "push": _cmd_push}
    return handlers[args.cmd](args)


def _resolve_serve_config(args: argparse.Namespace) -> ServeConfig:
    saved = config_mod.load_tool_config(TOOL_NAME)
    values = {
        "host": args.host or saved.get("host", "0.0.0.0"),
        "port": args.port or saved.get("port", DEFAULT_PORT),
        "user": args.user or saved.get("user", DEFAULT_USER),
        "password": args.password or saved.get("password", DEFAULT_PASSWORD),
        "dir": args.dir or saved.get("dir"),
        "organize": args.organize or saved.get("organize"),
        "web_port": args.web_port or saved.get("web_port", 8765),
    }
    kwargs = {k: v for k, v in values.items() if v is not None}
    if "dir" in kwargs:  # CLI/配置里叫 dir，ServeConfig 字段叫 root
        kwargs["root"] = kwargs.pop("dir")
    cfg = ServeConfig(**kwargs)
    if args.save:
        config_mod.save_tool_config(
            TOOL_NAME,
            {
                "host": cfg.host,
                "port": cfg.port,
                "user": cfg.user,
                "password": cfg.password,
                "dir": str(cfg.root),
                "organize": cfg.organize,
                "web_port": values["web_port"],
            },
        )
        success(f"配置已保存到 {config_mod.CONFIG_FILE}")
    return cfg


def _cmd_serve(args: argparse.Namespace) -> int:
    cfg = _resolve_serve_config(args)
    bus = EventBus()

    from tools.ftp.webui.app import WebState, create_app

    state = WebState(cfg, bus)
    web_server = None
    if args.web:
        import uvicorn

        app = create_app(state)
        web_server = uvicorn.Server(
            uvicorn.Config(app, host="127.0.0.1", port=cfg.web_port, log_level="warning")
        )
        threading.Thread(target=web_server.run, daemon=True, name="mactools-webui").start()

    _print_cheat_sheet(cfg, args.web)

    server = build_server(cfg, bus)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if web_server is not None:
            web_server.should_exit = True
        server.close_all()
        info("FTP 服务已停止")
    return 0


def _print_cheat_sheet(cfg: ServeConfig, web_enabled: bool) -> None:
    from rich.panel import Panel
    from rich.table import Table

    table = Table(show_header=False, box=None, pad_edge=False)
    table.add_row("[dim]显示名称[/dim]", "MAC")
    table.add_row("[dim]主机名称[/dim]", f"[bold]{get_lan_ip()}[/bold]")
    table.add_row("[dim]端口[/dim]", str(cfg.port))
    table.add_row("[dim]安全协议[/dim]", "关（v1 明文 FTP，请仅在可信内网使用）")
    table.add_row("[dim]指定目录[/dim]", "留空（传到接收目录根部）")
    table.add_row("[dim]目录层级[/dim]", "标准")
    table.add_row("[dim]文件名称相同[/dim]", "不覆盖")
    table.add_row("[dim]用户 / 密码[/dim]", f"{cfg.user} / {cfg.password}")
    table.add_row("[dim]被动模式[/dim]", "[bold]开[/bold]")
    table.add_row("[dim]FTP功能[/dim]", "开（连接成功后画面显示 FTP连接 图标）")

    console.print(
        Panel(
            table,
            title="相机端配置速查（MENU → 网络 → FTP传输 → FTP传输功能 → 服务器设置）",
            border_style="cyan",
        )
    )
    info(f"接收目录: {cfg.root}（归档模式 {cfg.organize}）")
    if web_enabled:
        info(f"Web 界面: [link=http://127.0.0.1:{cfg.web_port}]http://127.0.0.1:{cfg.web_port}[/link]")
    warn("若相机连不上：确认同一 Wi-Fi；macOS 防火墙放行 Python；相机端显示FTP错误信息查看详情。")
    console.print()


# ---------------------------------------------------------------- 通用客户端


def _client_target(args: argparse.Namespace) -> client.FtpTarget:
    password = args.password
    if args.user != "anonymous" and not password:
        password = getpass.getpass(f"FTP 密码 ({args.user}@{args.host}): ")
    return client.FtpTarget(
        host=args.host, port=args.port, user=args.user, password=password or "", tls=args.tls
    )


def _progress_factory(label: str):
    """每开始一个新文件就新建一行进度条（done 回退代表进入下一个文件）。"""
    from rich.progress import (
        BarColumn,
        DownloadColumn,
        Progress,
        TransferSpeedColumn,
        TimeElapsedColumn,
    )

    progress = Progress(
        "[cyan]{task.description}[/cyan]",
        BarColumn(),
        DownloadColumn(),
        TransferSpeedColumn(),
        TimeElapsedColumn(),
        console=console,
    )
    progress.start()
    state = {"task": None, "last": 0}

    def update(done: int, total: int) -> None:
        if state["task"] is None or done < state["last"]:
            if state["task"] is not None:
                progress.update(state["task"], visible=False)
            state["task"] = progress.add_task(label, total=total or None)
        state["last"] = done
        progress.update(state["task"], completed=done, total=total or None)

    return progress, update


def _event_logger():
    def on_event(kind: str, filename: str, size: int) -> None:
        if kind == "download":
            success(f"已下载 {filename}（{size:,} 字节）")
        elif kind == "upload":
            success(f"已上传 {filename}（{size:,} 字节）")
        elif kind == "dir-done":
            info(f"目录完成: {filename}")

    return on_event


def _cmd_ls(args: argparse.Namespace) -> int:
    from rich.table import Table

    try:
        entries = client.list_dir(_client_target(args), args.path)
    except Exception as exc:
        error(f"连接失败: {exc}")
        return 1

    table = Table(title=f"ftp://{args.host}:{args.port}/{args.path}")
    table.add_column("名称", style="cyan", no_wrap=True)
    table.add_column("类型")
    table.add_column("大小", justify="right")
    table.add_column("修改时间", style="dim")
    for entry in entries:
        table.add_row(
            entry["name"] + ("/" if entry["is_dir"] else ""),
            "目录" if entry["is_dir"] else "文件",
            "-" if entry["is_dir"] else f"{entry['size']:,}",
            entry["modify"],
        )
    console.print(table)
    return 0


def _cmd_pull(args: argparse.Namespace) -> int:
    progress, update = _progress_factory("下载")
    try:
        files = client.download(
            _client_target(args), args.remote, args.output,
            progress=update, on_event=_event_logger(),
        )
    except Exception as exc:
        error(f"下载失败: {exc}")
        return 1
    finally:
        progress.stop()
    success(f"共完成 {len(files)} 个文件 → {args.output}")
    return 0


def _cmd_push(args: argparse.Namespace) -> int:
    progress, update = _progress_factory("上传")
    try:
        items = client.upload(
            _client_target(args), args.local, args.remote,
            progress=update, on_event=_event_logger(),
        )
    except Exception as exc:
        error(f"上传失败: {exc}")
        return 1
    finally:
        progress.stop()
    success(f"共上传 {len(items)} 个条目 → {args.host}:{args.remote}")
    return 0
