# MacTools

Mac 个人工具箱：一个仓库收拢各种 Mac 上用的小工具，技术栈不限（Python 脚本、原生 Swift 应用……），统一通过 `mactools` 命令发现、构建、启动。

| 工具 | 命令 | 说明 | 形态 |
|------|------|------|------|
| [FTP 传输](tools/ftp/README.md) | `mactools ftp serve / ls / pull / push` | 索尼 A7C2 照片/视频无线接收（相机 FTP 推送）+ 通用 FTP 客户端 | Python |
| [采集卡预览录制](tools/capture/README.md) | `mactools capture` | USB 采集卡预览与 MP4 录制（Switch 2 等游戏机画面） | Swift 应用 |

## 快速开始

```bash
# 首次：创建虚拟环境并安装（在仓库根目录）
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'

.venv/bin/mactools list             # 所有工具及状态
.venv/bin/mactools ftp serve        # Python 工具：直接运行
.venv/bin/mactools capture          # 原生应用：首次自动构建，之后直接启动
```

原生应用的构建依赖 Xcode Command Line Tools（`swift`、`codesign`）。

## 启动器

| 命令 | 行为 |
|------|------|
| `mactools` / `mactools list` | 工具清单：名称、类型、状态、说明 |
| `mactools build [工具…]` | 构建需要构建的工具；不带参数 = 全部 |
| `mactools <工具> [参数…]` | 运行工具，参数原样透传 |

- **Python 工具**：在启动器进程内运行，`mactools ftp --help` 这类参数交给工具自己解析。
- **App 工具**（macOS 原生应用）：`mactools capture` 在产物不存在时先构建再打开；`mactools capture build` 强制重建；清单 `[actions]` 里的脚本可用 `mactools capture <action>` 在工具目录下执行（如 `dev`、`dmg`）。原生应用必须以 `.app` 包运行，摄像头/麦克风等系统权限才归属到应用，所以启动器只负责构建和 `open`，不做进程内调用。

## 目录结构

```
MacTools/
├── mactools/                 # 框架：只管发现、构建、启动
│   ├── cli.py                #   mactools 入口（list / build / 分发）
│   ├── registry.py           #   扫描 tools/*/tool.toml
│   ├── runner.py             #   python → 调入口；app → 构建后 open
│   └── common/               #   配置、日志等公共模块（Python 工具可复用）
├── tools/                    # 工具箱：一个工具一个目录，技术栈不限
│   ├── ftp/                  #   Python 工具
│   │   ├── tool.toml         #     工具清单
│   │   └── …                 #     工具自己的代码与 README
│   └── capture/              #   Swift 应用（SwiftPM 工程，自带 Scripts/）
│       ├── tool.toml
│       ├── Sources/ Support/ Scripts/
│       └── README.md
└── tests/                    # 框架测试 + Python 工具的单元测试
```

配置持久化在 `~/.mactools/config.json`（按工具名分节）。

## 新增工具

新建 `tools/<name>/`，放一份 `tool.toml` 清单即可被 `mactools` 发现，不需要改框架代码。

**Python 工具**：目录是普通的 Python 包（带 `__init__.py`，导入名 `tools.<name>`）。

```toml
[tool]
name = "ftp"
kind = "python"
description = "一句话说明（显示在 mactools list）"
entry = "tools.ftp.cli:main"     # 模块路径:函数，签名为 main(argv: list[str]) -> int
```

`main` 里自建 `ArgumentParser(prog="mactools <name>")` 解析透传来的参数并返回退出码；需要配置或日志时复用 `mactools/common/`。

**原生应用**：目录里是完整工程，清单告诉启动器怎么构建、产物在哪。

```toml
[tool]
name = "capture"
kind = "app"
description = "一句话说明"

[app]
artifact = "build/release/UsbCaptureCard.app"   # 相对本目录；不存在时先构建

[build]
command = ["Scripts/make-app.sh", "release"]    # 在工具目录下执行

[actions]                 # 可选：mactools capture <action>
dev = "Scripts/run-dev.sh"
```

约定：

- 每个工具目录自带 `README.md`；构建产物留在该目录内，由工具自己的 `.gitignore` 忽略。
- 工具名不能是 `list`、`build`（启动器内置命令）。

## 测试

```bash
.venv/bin/pytest
```
