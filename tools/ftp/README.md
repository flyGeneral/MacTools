# FTP 传输工具（索尼 A7C2 无线接收 + 通用 FTP 客户端）

## 原理（重要）

**A7C2 相机只内置 FTP 客户端，没有 FTP 服务端**（[官方帮助指南](https://helpguide.sony.net/di/ftp_2360/v1/zh-cn/contents/FTP_server_registration.html)）。也就是说：

- ✅ 相机 → Mac：Mac 跑本工具的 **FTP 服务端**（`serve`），相机在菜单里配置好服务器后主动把照片/视频推过来（手动选图传或开自动后台传输）。
- ❌ Mac → 相机：无法通过 FTP 直连相机拉取文件（相机不开放服务端口，也不能接收文件）。想"在电脑上浏览相机里的文件再挑选拉取"需要走相机的 Wi-Fi HTTP 接口（计划支持）或 USB。

## Mac 端：启动接收服务

```bash
python3 -m venv .venv          # 首次，在仓库根目录执行
.venv/bin/pip install -e '.[dev]'    # 首次，在仓库根目录执行

# 启动（FTP 服务端 + 本地 Web 界面）
.venv/bin/mactools ftp serve
```

启动后会打印一张 **相机配置速查表**（Mac 的局域网 IP、端口、账号密码等），照着在相机菜单里填一遍即可。Web 界面在 <http://127.0.0.1:8765>，可实时看到传输事件和已接收文件。

常用参数（`--save` 可保存为默认值，配置文件在 `~/.mactools/config.json`）：

```bash
mactools ftp serve --port 2121 --user sony --password sony1234 \
                   --dir ~/Pictures/SonyA7C2 --organize type-date
```

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `--port` | 2121 | FTP 监听端口 |
| `--user` / `--password` | sony / sony1234 | 登录账号 |
| `--dir` | ~/Pictures/SonyA7C2 | 接收目录 |
| `--organize` | type-date | `flat` 全部平铺 / `type` 按 photos·videos 分类 / `type-date` 分类再按日期分目录 |
| `--no-web` | 启用 Web | 关闭本地 Web 界面 |
| `--web-port` | 8765 | Web 界面端口（仅绑定 127.0.0.1） |

传输中断的半截文件会移入接收目录的 `.partial/` 保存，不会当作完整文件归档。

## 相机端：一次性配置

MENU →（网络）→ **FTP传输** → **FTP传输功能** → **服务器设置** → **服务器1**：

| 相机菜单项 | 填什么 |
|------------|--------|
| 显示名称 | 随意，如 `MAC` |
| 主机名称 | 速查表里的 Mac 局域网 IP |
| 安全协议 | 关（v1 明文 FTP；相机支持 FTPES，后续版本可加加密） |
| 端口 | 2121（或你自定义的 `--port`） |
| 指定目录 | 留空（传到接收目录根部，归档交给 Mac 端整理） |
| 目录层级 | 标准 |
| 文件名称相同 | 不覆盖 |
| 用户 / 密码 | 速查表里的账号密码 |
| 被动模式 | **开**（务必） |

然后 **FTP传输功能** → **FTP功能** → 开。连接成功后拍摄/回放画面会显示「FTP连接」图标。

两种传输方式：

1. **手动传**：回放照片时按 MENU → FTP传输（可传单张/多张/当日全部）。
2. **自动后台传输**：`FTP传输功能` → `FTP传输` 设为 `自动`，边拍边传（照片和视频都支持；也可只传带 Shot Mark 或受保护的影像）。

> 提示：A7C2 同时上传两个文件时会开两个并行连接，服务端已放宽单 IP 并发限制（16），无需担心。无线省电模式可能导致 Wi-Fi 中断，相机离路由器近一点。

## 故障排查

| 现象 | 处理 |
|------|------|
| 相机显示「FTP连接错误」图标 | 相机：`显示FTP错误信息` 看具体原因；Mac：确认 `serve` 在跑、IP 填对（速查表） |
| 同一 Wi-Fi 但连不上 | macOS 防火墙（系统设置 → 网络 → 防火墙）放行 Python 接入；确认非访客网络隔离 |
| 传到一半失败 | 检查 `.partial/`；弱信号下建议有线（USB-LAN 转接） |
| 文件重名 | 服务端自动追加 `_1/_2` 序号，不会覆盖 |

## 通用 FTP 客户端

同一个模块也能当普通 FTP 客户端用（连 NAS、旧服务器等）：

```bash
mactools ftp ls 192.168.1.10 /video                       # 列目录
mactools ftp pull 192.168.1.10 /video -o ./downloads      # 下载（目录递归）
mactools ftp push 192.168.1.10 ./clip.mp4 /video          # 上传（目录递归）
mactools ftp ls 192.168.1.10 -u admin -p secret --tls     # FTPS
```

不指定 `-p` 时会交互式询问密码；账号缺省为 `anonymous`。

Web 界面里也有客户端卡片：填好主机账号后「浏览」，选中文件/目录下载，或填本地路径上传。

## 局限与后续计划

- v1 为明文 FTP，适合家庭内网；FTPS（相机端支持 FTPES）是下一步。
- 「Mac 直连相机拉取」需要索尼 Wi-Fi HTTP API（非官方文档化），单独立项。
