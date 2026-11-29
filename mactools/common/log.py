"""统一的 rich 日志输出。"""

from __future__ import annotations

from rich.console import Console
from rich.text import Text

console = Console(highlight=False)


def info(message: str) -> None:
    console.print(message)


def success(message: str) -> None:
    console.print(f"[green]✔[/green] {message}")


def warn(message: str) -> None:
    console.print(f"[yellow]![/yellow] {message}")


def error(message: str) -> None:
    console.print(f"[red]✘[/red] {message}")


def kv(key: str, value: str) -> None:
    console.print(Text(key + "  ", style="dim") + Text(value))
