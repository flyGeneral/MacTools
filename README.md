# MacTools

Mac 个人工具箱：每个工具一个模块目录，统一通过 `mactools` 命令调用。已收录工具：

| 工具 | 命令 | 说明 | 状态 |
|------|------|------|------|
| [FTP 传输](tools/ftp/README.md) | `mactools ftp serve / ls / pull / push` | 索尼 A7C2 照片/视频无线接收（相机 FTP 推送）+ 通用 FTP 客户端 | ✅ 可用 |
| USB 录制 | `mactools usb-record …` | 预留 | 计划中 |

## 快速开始

```bash
# 首次：创建虚拟环境并安装
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'

# 索尼 A7C2 接收服务（FTP 服务端 + 本地 Web 界面）
.venv/bin/mactools ftp serve

# 通用 FTP 客户端（NAS 等）
.venv/bin/mactools ftp ls 192.168.1.10
.venv/bin/mactools ftp pull 192.168.1.10 /video -o ./downloads
.venv/bin/mactools ftp push 192.168.1.10 ./clip.mp4 /video
```

详细用法与相机端菜单配置见 [tools/ftp/README.md](tools/ftp/README.md)。

## 目录结构

```
MacTools/
├── mactools/            # 顶层包：CLI 分发器、工具注册表、公共模块
│   ├── cli.py           # mactools 命令入口
│   ├── registry.py      # 工具注册表
│   └── common/          # config / log / net 等公共工具
├── tools/
│   └── ftp/             # FTP 工具模块（索尼 A7C2 + 通用客户端）
│       ├── server.py    # FTP 服务端（接收相机推送）
│       ├── client.py    # FTP 客户端（下载/上传）
│       ├── organizer.py # 接收文件归档
│       ├── webui/       # 本地 Web 界面
│       └── README.md    # 用法 + 相机端配置教程
└── tests/
```

配置持久化在 `~/.mactools/config.json`（CLI 参数覆盖默认值，`--save` 写回）。

## 新增工具

1. 新建 `tools/<tool_name>/` 目录，写 `cli.py`，约定两个接口：
   - `DESCRIPTION: str` —— 命令帮助文案
   - `build_parser(parser)` / `main(args)` —— 子命令定义与入口
2. 在 `mactools/registry.py` 的 `TOOLS` 字典中登记一行即可被 `mactools` 命令发现。
3. 可复用 `mactools/common/` 下的配置、日志、网络工具。

## 测试

```bash
.venv/bin/pytest
```
