"""按工具类型分发运行：python → 进程内调用入口；app → 构建 / 打开 / 执行动作。

Python 工具与启动器同进程，参数原样透传；原生应用只做"缺产物先构建，再 open"，
不介入其内部（摄像头/麦克风等权限归属 .app 包，必须在 app 进程里申请）。
"""

from __future__ import annotations

import importlib
import shlex
import subprocess
from typing import Callable, List

from mactools.common.log import console, error, info
from mactools.registry import AppTool, PythonTool, ToolSpec

EXIT_USAGE = 2


def run(tool: ToolSpec, argv: List[str]) -> int:
    """运行工具，返回退出码。"""
    if isinstance(tool, PythonTool):
        return _run_python(tool, argv)
    return _run_app(tool, argv)


# ---------------------------------------------------------------- python


def load_entry(entry: str) -> Callable[[List[str]], int]:
    """把 "tools.ftp.cli:main" 解析成可调用对象；导入失败向上抛。"""
    module_path, _, attr = entry.partition(":")
    return getattr(importlib.import_module(module_path), attr)


def _run_python(tool: PythonTool, argv: List[str]) -> int:
    try:
        entry = load_entry(tool.entry)
    except Exception as exc:
        error(f"无法加载工具 {tool.name}（{tool.entry}）：{exc}")
        info("依赖可能没装全，试试在仓库根目录执行：.venv/bin/pip install -e '.[dev]'")
        return EXIT_USAGE
    return int(entry(argv) or 0)


# ---------------------------------------------------------------- app


def build(tool: AppTool) -> int:
    """在工具目录下执行构建脚本；输出与退出码原样透传。"""
    info(f"构建 {tool.name}：{shlex.join(tool.build_command)}")
    return subprocess.run(tool.build_command, cwd=str(tool.dir)).returncode


def open_app(tool: AppTool) -> int:
    """启动应用；产物不存在时先构建一次。"""
    if not tool.artifact.exists():
        info(f"{tool.name} 尚未构建，先构建一次（之后会直接启动）…")
        code = build(tool)
        if code:
            return code
    return subprocess.run(["open", str(tool.artifact)]).returncode


def _run_app(tool: AppTool, argv: List[str]) -> int:
    if not argv:
        return open_app(tool)

    action, rest = argv[0], argv[1:]
    if action == "build":
        if rest:
            error("build 不接受额外参数")
            return EXIT_USAGE
        return build(tool)
    if action in ("-h", "--help"):
        print_app_help(tool)
        return 0

    script = tool.actions.get(action)
    if script is None:
        error(f"未知操作 '{action}'。可用：build" + "".join(f"，{name}" for name in tool.actions))
        return EXIT_USAGE
    return subprocess.run(shlex.split(script) + rest, cwd=str(tool.dir)).returncode


def print_app_help(tool: AppTool) -> None:
    from rich.table import Table
    from rich.text import Text

    # 中文按显示宽度对齐交给 rich；单元格用 Text 构造，避免描述里的方括号被当成标记
    table = Table(show_header=False, box=None, pad_edge=False)
    table.add_row(Text("用法", style="dim"), Text(f"mactools {tool.name} [操作] [参数...]"))
    table.add_row("", "")
    table.add_row(Text(tool.description, style="dim"), "")
    table.add_row("", "")
    table.add_row("（无参数）", "启动应用（产物不存在时先构建）")
    table.add_row("build", "重新构建")
    for name, script in tool.actions.items():
        table.add_row(Text(name), Text(script))
    console.print(table)
