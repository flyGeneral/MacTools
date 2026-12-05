"""registry：tool.toml 清单的扫描与解析。"""

from pathlib import Path

import pytest

from mactools.registry import (
    AppTool,
    ManifestError,
    PythonTool,
    find,
    load_tools,
    parse_manifest,
)

ROOT = Path(__file__).resolve().parent.parent


def _write_tool(root: Path, name: str, body: str) -> Path:
    tool_dir = root / name
    tool_dir.mkdir(parents=True)
    manifest = tool_dir / "tool.toml"
    manifest.write_text(body, encoding="utf-8")
    return manifest


# ---------------------------------------------------------------- 解析


def test_load_python_tool(tmp_path):
    _write_tool(
        tmp_path, "ftp",
        '[tool]\nname = "ftp"\nkind = "python"\ndescription = "FTP 传输"\n'
        'entry = "tools.ftp.cli:main"\n',
    )
    tool = load_tools(tmp_path)["ftp"]
    assert isinstance(tool, PythonTool)
    assert tool.entry == "tools.ftp.cli:main"
    assert tool.dir == tmp_path / "ftp"
    assert tool.description == "FTP 传输"


def test_load_app_tool(tmp_path):
    _write_tool(
        tmp_path, "cap",
        '[tool]\nname = "capture"\nkind = "app"\ndescription = "采集卡"\n\n'
        '[app]\nartifact = "build/release/X.app"\n\n'
        '[build]\ncommand = ["Scripts/make-app.sh", "release"]\n\n'
        '[actions]\ndev = "Scripts/run-dev.sh"\n',
    )
    tool = load_tools(tmp_path)["capture"]
    assert isinstance(tool, AppTool)
    assert tool.name == "capture"
    assert tool.artifact == tmp_path / "cap" / "build/release/X.app"
    assert tool.build_command == ["Scripts/make-app.sh", "release"]
    assert tool.actions == {"dev": "Scripts/run-dev.sh"}


def test_app_command_may_be_a_plain_string_and_actions_optional(tmp_path):
    _write_tool(
        tmp_path, "cap",
        '[tool]\nname = "cap"\nkind = "app"\ndescription = "d"\n\n'
        '[app]\nartifact = "X.app"\n\n[build]\ncommand = "make.sh"\n',
    )
    tool = load_tools(tmp_path)["cap"]
    assert tool.build_command == ["make.sh"]
    assert tool.actions == {}


# ---------------------------------------------------------------- 扫描


def test_dirs_without_manifest_are_ignored(tmp_path):
    (tmp_path / "stray").mkdir()
    (tmp_path / "notes.md").write_text("x", encoding="utf-8")
    assert load_tools(tmp_path) == {}


def test_missing_tools_dir_is_empty(tmp_path):
    assert load_tools(tmp_path / "nope") == {}


def test_names_are_sorted_and_findable(tmp_path):
    for name in ("zeta", "alpha"):
        _write_tool(
            tmp_path, name,
            f'[tool]\nname = "{name}"\nkind = "python"\ndescription = "d"\n'
            'entry = "tests.fake_tool:main"\n',
        )
    tools = load_tools(tmp_path)
    assert list(tools) == ["alpha", "zeta"]
    assert find("zeta", tools).name == "zeta"
    assert find("nope", tools) is None


# ---------------------------------------------------------------- 报错要指出文件位置


@pytest.mark.parametrize(
    "body, fragment",
    [
        ("[tool]\nkind = \"python\"\ndescription = \"d\"\n", "缺少 name"),
        ("[tool]\nname = \"t\"\nkind = \"python\"\ndescription = \"d\"\n", "缺少 entry"),
        ('[tool]\nname = "t"\nkind = "python"\ndescription = "d"\nentry = "pkg.cli"\n', "entry 需形如"),
        ('[tool]\nname = "t"\nkind = "binary"\ndescription = "d"\n', "未知 kind"),
        ("[tool]\nname = \"t\"\n", "缺少 kind"),
        ("description = \"没有 [tool] 节\"\n", "缺少 [tool]"),
        ('[tool]\nname = "t"\nkind = "app"\ndescription = "d"\n[build]\ncommand = "make.sh"\n', "[app] 缺少 artifact"),
        ('[tool]\nname = "t"\nkind = "app"\ndescription = "d"\n[app]\nartifact = "X.app"\n', "command 需为非空"),
        ('[tool]\nname = "t"\nkind = "app"\ndescription = "d"\n[app]\nartifact = "X.app"\n'
         '[build]\ncommand = "make.sh"\n[actions]\ndev = 3\n', "[actions]"),
        ("[tool]\nname = \"未闭合\n", "TOML 解析失败"),
    ],
)
def test_bad_manifest_names_the_file(tmp_path, body, fragment):
    manifest = _write_tool(tmp_path, "t", body)
    with pytest.raises(ManifestError) as excinfo:
        parse_manifest(manifest)
    assert str(manifest) in str(excinfo.value)
    assert fragment in str(excinfo.value)


def test_tool_name_cannot_shadow_builtin_commands(tmp_path):
    _write_tool(
        tmp_path, "list",
        '[tool]\nname = "list"\nkind = "python"\ndescription = "d"\nentry = "a.b:main"\n',
    )
    with pytest.raises(ManifestError, match="内置命令冲突"):
        load_tools(tmp_path)


def test_duplicate_tool_names(tmp_path):
    for d in ("a", "b"):
        _write_tool(
            tmp_path, d,
            '[tool]\nname = "same"\nkind = "python"\ndescription = "d"\nentry = "a.b:main"\n',
        )
    with pytest.raises(ManifestError, match="重复"):
        load_tools(tmp_path)


# ---------------------------------------------------------------- 真实工具箱


def test_real_toolbox_is_wired():
    tools = load_tools()
    assert isinstance(tools["ftp"], PythonTool)
    capture = tools["capture"]
    assert isinstance(capture, AppTool)
    assert (capture.dir / "Package.swift").exists()
    assert capture.build_command == ["Scripts/make-app.sh", "release"]
    assert {"dev", "dmg"} <= set(capture.actions)


def test_native_tool_dirs_are_not_python_packages():
    """tools/capture 里是 Swift 工程；打包时不能被当成 Python 包。"""
    from setuptools import find_packages

    packages = find_packages(str(ROOT), include=["mactools*", "tools*"])
    assert "tools.ftp" in packages
    assert not any(p.startswith("tools.capture") for p in packages)
