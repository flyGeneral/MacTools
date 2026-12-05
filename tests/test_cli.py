"""启动器：list / build / 参数透传 / app 的构建与打开。

subprocess.run 一律替换成记录调用的替身，测试不会真的构建或打开应用。
"""

import subprocess
from pathlib import Path

import pytest

from mactools import __version__, cli, runner
from mactools.common.log import console
from mactools.registry import load_tools

PYTHON_TOOL = """
[tool]
name = "pytool"
kind = "python"
description = "测试用 Python 工具"
entry = "tests.fake_tool:main"
"""

APP_TOOL = """
[tool]
name = "cap"
kind = "app"
description = "测试用应用"

[app]
artifact = "build/release/Cap.app"

[build]
command = ["make.sh", "release"]

[actions]
dev = "dev.sh"
"""


class FakeRun:
    """替身 subprocess.run：记录每次调用 (args, kwargs)，一律返回退出码 0。"""

    def __init__(self):
        self.calls = []

    def __call__(self, args, **kwargs):
        args = list(args)
        self.calls.append((args, kwargs))
        return subprocess.CompletedProcess(args, 0)

    @property
    def argvs(self):
        return [args for args, _ in self.calls]


@pytest.fixture
def fake_run(monkeypatch):
    fake = FakeRun()
    monkeypatch.setattr(runner.subprocess, "run", fake)
    return fake


def _add_tool(tools_dir: Path, dirname: str, body: str) -> Path:
    tool_dir = tools_dir / dirname
    tool_dir.mkdir(parents=True)
    (tool_dir / "tool.toml").write_text(body, encoding="utf-8")
    return tool_dir


@pytest.fixture
def toolbox(tmp_path, monkeypatch):
    """临时工具箱：一个 python 工具 + 一个 app 工具，并让 cli 从这里读清单。"""
    tools = tmp_path / "tools"
    _add_tool(tools, "pytool", PYTHON_TOOL)
    app_dir = _add_tool(tools, "cap", APP_TOOL)
    (app_dir / "build" / "release").mkdir(parents=True)  # 只建父目录，产物本身不存在
    monkeypatch.setattr(cli, "load_tools", lambda: load_tools(tools))
    return tools


@pytest.fixture
def cap(toolbox):
    return load_tools(toolbox)["cap"]


# ---------------------------------------------------------------- list / help


def test_no_args_and_list_show_every_tool(toolbox, capsys):
    for argv in ([], ["list"]):
        assert cli.main(argv) == 0
    out = capsys.readouterr().out
    assert "cap" in out and "pytool" in out
    assert "测试用应用" in out and "测试用 Python 工具" in out


def test_list_reports_build_state(cap, capsys):
    cli.main(["list"])
    out = capsys.readouterr().out
    assert "未构建" in out and "就绪" in out
    cap.artifact.mkdir()
    cli.main(["list"])
    assert "已构建" in capsys.readouterr().out


def test_help_and_version(toolbox, capsys):
    assert cli.main(["--help"]) == 0
    assert "mactools cap" in capsys.readouterr().out
    assert cli.main(["--version"]) == 0
    assert f"mactools {__version__}" in capsys.readouterr().out


def test_unknown_tool_exits_with_usage(toolbox, capsys):
    assert cli.main(["nope"]) == cli.EXIT_USAGE
    out = capsys.readouterr().out
    assert "未知工具" in out and "mactools list" in out


def test_broken_manifest_is_reported(tmp_path, monkeypatch, capsys):
    tools = tmp_path / "tools"
    manifest = _add_tool(tools, "broken", "[tool]\nname = \"x\n")
    monkeypatch.setattr(cli, "load_tools", lambda: load_tools(tools))
    monkeypatch.setattr(console, "width", 250)  # 非终端下 rich 默认按 80 列折行，会切碎长路径
    assert cli.main(["list"]) == cli.EXIT_USAGE
    assert str(manifest) in capsys.readouterr().out


def test_ctrl_c_returns_130(toolbox, monkeypatch):
    def interrupted(tool, argv):
        raise KeyboardInterrupt

    monkeypatch.setattr(runner, "run", interrupted)
    assert cli.main(["pytool"]) == 130


# ---------------------------------------------------------------- python 工具


def test_python_tool_receives_argv_verbatim(toolbox, capsys):
    assert cli.main(["pytool", "serve", "--port", "2121", "x y"]) == 7  # fake_tool 的固定退出码
    assert "['serve', '--port', '2121', 'x y']" in capsys.readouterr().out


def test_python_tool_with_missing_dependency(tmp_path, monkeypatch, capsys):
    tools = tmp_path / "tools"
    _add_tool(
        tools, "broken",
        '[tool]\nname = "broken"\nkind = "python"\ndescription = "d"\n'
        'entry = "tests.no_such_module:main"\n',
    )
    monkeypatch.setattr(cli, "load_tools", lambda: load_tools(tools))
    assert cli.main(["list"]) == 0
    assert "依赖缺失" in capsys.readouterr().out
    assert cli.main(["broken"]) == cli.EXIT_USAGE
    assert "无法加载工具 broken" in capsys.readouterr().out


# ---------------------------------------------------------------- app 工具


def test_app_opens_existing_artifact_without_building(cap, fake_run):
    cap.artifact.mkdir()
    assert cli.main(["cap"]) == 0
    assert fake_run.argvs == [["open", str(cap.artifact)]]


def test_app_builds_before_first_open(cap, fake_run, monkeypatch):
    def run(args, **kwargs):
        if args[0] == "make.sh":
            cap.artifact.mkdir()  # 构建成功 = 产物出现
        return fake_run(args, **kwargs)

    monkeypatch.setattr(runner.subprocess, "run", run)
    assert cli.main(["cap"]) == 0
    assert fake_run.argvs == [["make.sh", "release"], ["open", str(cap.artifact)]]
    assert fake_run.calls[0][1] == {"cwd": str(cap.dir)}  # 构建脚本在工具目录下执行


def test_app_is_not_opened_when_build_fails(cap, fake_run, monkeypatch):
    monkeypatch.setattr(runner.subprocess, "run", lambda args, **kw: subprocess.CompletedProcess(args, 3))
    assert cli.main(["cap"]) == 3
    assert fake_run.calls == []


def test_app_build_action_rebuilds(cap, fake_run):
    cap.artifact.mkdir()  # 已有产物也照样重建
    assert cli.main(["cap", "build"]) == 0
    assert fake_run.argvs == [["make.sh", "release"]]


def test_app_build_rejects_extra_args(cap, fake_run, capsys):
    assert cli.main(["cap", "build", "debug"]) == cli.EXIT_USAGE
    assert fake_run.calls == []


def test_app_action_runs_script_in_tool_dir(cap, fake_run):
    assert cli.main(["cap", "dev", "--verbose"]) == 0
    assert fake_run.argvs == [["dev.sh", "--verbose"]]
    assert fake_run.calls[0][1] == {"cwd": str(cap.dir)}


def test_app_unknown_action_lists_alternatives(cap, fake_run, capsys):
    assert cli.main(["cap", "explode"]) == cli.EXIT_USAGE
    out = capsys.readouterr().out
    assert "未知操作 'explode'" in out and "build" in out and "dev" in out
    assert fake_run.calls == []


def test_app_help_lists_actions(cap, fake_run, capsys):
    assert cli.main(["cap", "--help"]) == 0
    out = capsys.readouterr().out
    assert "dev.sh" in out and "build" in out
    assert fake_run.calls == []


# ---------------------------------------------------------------- build 命令


def test_build_without_names_targets_every_app(toolbox, fake_run):
    _add_tool(toolbox, "cap2", APP_TOOL.replace('"cap"', '"cap2"'))
    assert cli.main(["build"]) == 0
    assert fake_run.argvs == [["make.sh", "release"], ["make.sh", "release"]]


def test_build_named_python_tool_is_skipped(toolbox, fake_run, capsys):
    assert cli.main(["build", "pytool"]) == 0
    assert fake_run.calls == []
    assert "无需构建" in capsys.readouterr().out


def test_build_with_no_apps_says_so(tmp_path, monkeypatch, capsys):
    tools = tmp_path / "tools"
    _add_tool(tools, "pytool", PYTHON_TOOL)
    monkeypatch.setattr(cli, "load_tools", lambda: load_tools(tools))
    assert cli.main(["build"]) == 0
    assert "没有需要构建的工具" in capsys.readouterr().out


def test_build_unknown_tool_exits(toolbox, fake_run):
    assert cli.main(["build", "nope"]) == cli.EXIT_USAGE
    assert fake_run.calls == []


def test_build_stops_at_first_failure(toolbox, monkeypatch):
    _add_tool(toolbox, "aaa", APP_TOOL.replace('"cap"', '"aaa"'))
    calls = []
    codes = iter([5, 0])

    def run(args, **kwargs):
        calls.append(list(args))
        return subprocess.CompletedProcess(args, next(codes))

    monkeypatch.setattr(runner.subprocess, "run", run)
    assert cli.main(["build"]) == 5
    assert len(calls) == 1  # 第一个失败后，退出码透传，后面的不再构建


# ---------------------------------------------------------------- 真实工具箱


def test_real_ftp_help_passes_through(capsys):
    with pytest.raises(SystemExit) as excinfo:  # argparse 的 --help 直接退出进程，退出码 0
        cli.main(["ftp", "--help"])
    assert excinfo.value.code == 0
    out = capsys.readouterr().out
    assert "usage: mactools ftp" in out and "serve" in out
