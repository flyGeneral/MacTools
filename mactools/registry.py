"""工具注册表：扫描 tools/*/tool.toml，把清单解析成 ToolSpec。

新增工具 = 新建 tools/<name>/ 并放一份 tool.toml，无需改动本文件。

kind:
    python  进程内 CLI。entry 形如 "tools.ftp.cli:main"，
            指向的函数签名为 main(argv: list[str]) -> int
    app     macOS 原生应用。产物（app.artifact）不存在时用 build.command 构建，再 open；
            actions 是 `mactools <name> <action>` 对应的脚本（cwd = 工具目录）
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

if sys.version_info >= (3, 11):
    import tomllib
else:  # Python 3.9 / 3.10 标准库没有 tomllib
    import tomli as tomllib

MANIFEST_NAME = "tool.toml"
TOOLS_DIR = Path(__file__).resolve().parent.parent / "tools"

KIND_PYTHON = "python"
KIND_APP = "app"

# 顶层启动器的内置命令，工具不能与之重名
RESERVED_NAMES = {"list", "build", "-h", "--help", "--version"}


class ManifestError(Exception):
    """清单缺失或字段不合法；message 里带清单路径，便于定位。"""


@dataclass(frozen=True)
class ToolSpec:
    name: str
    kind: str
    description: str
    dir: Path


@dataclass(frozen=True)
class PythonTool(ToolSpec):
    entry: str


@dataclass(frozen=True)
class AppTool(ToolSpec):
    artifact: Path        # 已解析为绝对路径
    build_command: List[str]
    actions: Dict[str, str]


def load_tools(tools_dir: Path = TOOLS_DIR) -> Dict[str, ToolSpec]:
    """扫描 tools_dir 下所有带 tool.toml 的子目录，返回 {工具名: ToolSpec}（按名排序）。"""
    if not tools_dir.exists():
        return {}
    tools: Dict[str, ToolSpec] = {}
    for manifest in sorted(tools_dir.glob(f"*/{MANIFEST_NAME}")):
        tool = parse_manifest(manifest)
        if tool.name in RESERVED_NAMES:
            raise ManifestError(f"{manifest}: 工具名 '{tool.name}' 与启动器内置命令冲突")
        if tool.name in tools:
            other = tools[tool.name].dir / MANIFEST_NAME
            raise ManifestError(f"{manifest}: 工具名 '{tool.name}' 与 {other} 重复")
        tools[tool.name] = tool
    return tools


def find(name: str, tools: Dict[str, ToolSpec]) -> Optional[ToolSpec]:
    """按名取工具；没有则返回 None。"""
    return tools.get(name)


def parse_manifest(path: Path) -> ToolSpec:
    """解析单个 tool.toml；任何问题都抛 ManifestError 并指出文件位置。"""
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        raise ManifestError(f"{path}: TOML 解析失败: {exc}") from exc
    except OSError as exc:
        raise ManifestError(f"{path}: 无法读取: {exc}") from exc

    tool = data.get("tool")
    if not isinstance(tool, dict):
        raise ManifestError(f"{path}: 缺少 [tool] 节")

    common = {
        "name": _required(path, tool, "name"),
        "kind": _required(path, tool, "kind"),
        "description": _required(path, tool, "description"),
        "dir": path.parent,
    }

    if common["kind"] == KIND_PYTHON:
        entry = _required(path, tool, "entry")
        if ":" not in entry or entry.endswith(":"):
            raise ManifestError(f'{path}: [tool] entry 需形如 "tools.ftp.cli:main"，当前为 "{entry}"')
        return PythonTool(entry=entry, **common)

    if common["kind"] == KIND_APP:
        app = data.get("app", {})
        build = data.get("build", {})
        actions = data.get("actions", {})
        artifact = _required(path, app, "artifact", section_name="app")
        command = build.get("command")
        if isinstance(command, str):
            command = [command]
        if (
            not isinstance(command, list)
            or not command
            or not all(isinstance(part, str) and part for part in command)
        ):
            raise ManifestError(f'{path}: [build] command 需为非空的字符串数组，如 ["Scripts/build.sh"]')
        if not isinstance(actions, dict) or not all(
            isinstance(k, str) and isinstance(v, str) and v for k, v in actions.items()
        ):
            raise ManifestError(f"{path}: [actions] 需为 {{操作名: 脚本}} 的字符串映射")
        return AppTool(
            artifact=path.parent / artifact,
            build_command=list(command),
            actions=dict(actions),
            **common,
        )

    raise ManifestError(f'{path}: 未知 kind "{common["kind"]}"（可选：{KIND_PYTHON} / {KIND_APP}）')


def _required(path: Path, section: dict, key: str, section_name: str = "tool") -> str:
    value = section.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ManifestError(f"{path}: [{section_name}] 缺少 {key}")
    return value
