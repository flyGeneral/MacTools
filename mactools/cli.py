"""mactools 启动器入口。

    mactools                    工具清单
    mactools list               同上
    mactools build [工具...]    构建需要构建的工具（不带参数 = 全部）
    mactools <工具> [参数...]   运行工具，参数原样透传

工具来自 tools/*/tool.toml 清单（见 mactools/registry.py）。顶层只做轻量分发，
不预先 import 任何工具；各工具的 --help 由工具自己打印。
"""

from __future__ import annotations

import sys
from typing import Dict, List, Optional

from rich.table import Table
from rich.text import Text

from mactools import __version__, runner
from mactools.common.log import console, error, info
from mactools.registry import (
    KIND_APP,
    KIND_PYTHON,
    AppTool,
    ManifestError,
    ToolSpec,
    load_tools,
)

EXIT_USAGE = 2


def main(argv: Optional[List[str]] = None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)

    if not argv or argv[0] == "list":
        return cmd_list()
    if argv[0] in ("-h", "--help"):
        print_usage()
        return 0
    if argv[0] == "--version":
        print(f"mactools {__version__}")
        return 0
    if argv[0] == "build":
        return cmd_build(argv[1:])

    tools = _registry()
    if tools is None:
        return EXIT_USAGE
    tool = tools.get(argv[0])
    if tool is None:
        error(f"未知工具 '{argv[0]}'")
        print_usage()
        return EXIT_USAGE
    try:
        return runner.run(tool, argv[1:])
    except KeyboardInterrupt:
        print()
        return 130


def _registry() -> Optional[Dict[str, ToolSpec]]:
    """读取工具清单；出错时打印原因并返回 None。"""
    try:
        return load_tools()
    except ManifestError as exc:
        error(str(exc))
        return None


# ---------------------------------------------------------------- list


def cmd_list() -> int:
    tools = _registry()
    if tools is None:
        return EXIT_USAGE

    table = Table(title="MacTools 工具清单")
    table.add_column("工具", style="cyan", no_wrap=True)
    table.add_column("类型")
    table.add_column("状态")
    table.add_column("说明")
    for tool in tools.values():
        table.add_row(Text(tool.name), Text(_kind_label(tool)), _status(tool), Text(tool.description))
    console.print(table)
    return 0


def _kind_label(tool: ToolSpec) -> str:
    return {KIND_PYTHON: "Python", KIND_APP: "App"}.get(tool.kind, tool.kind)


def _status(tool: ToolSpec) -> Text:
    """app 看产物在不在；python 试导入入口，依赖没装全会在这里暴露。"""
    if isinstance(tool, AppTool):
        if tool.artifact.exists():
            return Text("已构建", style="green")
        return Text(f"未构建（mactools {tool.name} build）", style="yellow")
    try:
        runner.load_entry(tool.entry)
    except Exception:
        return Text("依赖缺失", style="red")
    return Text("就绪", style="green")


# ---------------------------------------------------------------- help


def print_usage() -> None:
    tools = _registry()
    console.print(Text("用法: ", style="bold") + Text("mactools <工具> [参数...]"))
    console.print(Text("      ") + Text("mactools list | build [工具...]"))
    console.print()
    console.print(Text("命令", style="bold"))
    console.print("  list              列出所有工具及状态")
    console.print("  build [工具...]   构建需要构建的工具（不带参数 = 全部）")
    if not tools:
        return
    console.print()
    console.print(Text("工具", style="bold"))
    rows = Table(show_header=False, box=None, pad_edge=False)
    for tool in tools.values():
        rows.add_row(Text(f"mactools {tool.name}", style="cyan"), Text(tool.description))
    console.print(rows)


# ---------------------------------------------------------------- build


def cmd_build(names: List[str]) -> int:
    tools = _registry()
    if tools is None:
        return EXIT_USAGE

    if names:
        targets: List[ToolSpec] = []
        for name in names:
            tool = tools.get(name)
            if tool is None:
                error(f"未知工具 '{name}'")
                return EXIT_USAGE
            targets.append(tool)
    else:
        targets = [tool for tool in tools.values() if isinstance(tool, AppTool)]
        if not targets:
            info("没有需要构建的工具")
            return 0

    for tool in targets:
        if isinstance(tool, AppTool):
            code = runner.build(tool)
            if code:
                return code
        else:
            info(f"{tool.name} 是 {_kind_label(tool)} 类工具，无需构建")
    return 0


if __name__ == "__main__":
    sys.exit(main())
