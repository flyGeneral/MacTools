"""配置持久化：~/.mactools/config.json，按工具名分节存储。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

CONFIG_DIR = Path.home() / ".mactools"
CONFIG_FILE = CONFIG_DIR / "config.json"


def _read_all() -> Dict[str, Any]:
    if not CONFIG_FILE.exists():
        return {}
    try:
        return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


def load_tool_config(tool: str) -> Dict[str, Any]:
    """读取某个工具的配置节，没有则返回空 dict。"""
    return _read_all().get(tool, {})


def save_tool_config(tool: str, data: Dict[str, Any]) -> None:
    """合并写入某个工具的配置节（保留其他工具的配置）。"""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    all_cfg = _read_all()
    section = all_cfg.setdefault(tool, {})
    section.update(data)
    CONFIG_FILE.write_text(json.dumps(all_cfg, indent=2, ensure_ascii=False), encoding="utf-8")
