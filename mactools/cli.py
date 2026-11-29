"""顶层 CLI：`mactools <tool> <subcommand> ...`，按 registry 分发到各工具模块。"""

from __future__ import annotations

import argparse
import importlib
import sys
from typing import List, Optional

from mactools import __version__
from mactools.registry import TOOLS


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mactools",
        description="Mac 个人工具箱（ftp 传输、usb 录制等）",
    )
    parser.add_argument("--version", action="version", version=f"mactools {__version__}")
    sub = parser.add_subparsers(dest="tool", metavar="<tool>", required=True)

    for name, module_path in TOOLS.items():
        mod = importlib.import_module(module_path)
        tool_parser = sub.add_parser(name, help=getattr(mod, "DESCRIPTION", ""))
        mod.build_parser(tool_parser)
        tool_parser.set_defaults(tool_module=mod)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(getattr(args, "tool_module").main(args) or 0)
    except KeyboardInterrupt:
        print()
        return 130


if __name__ == "__main__":
    sys.exit(main())
