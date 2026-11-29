"""工具注册表：新增工具只需在此登记一行。

每个工具模块需要暴露：
    DESCRIPTION: str        -- 命令帮助文案
    build_parser(parser)    -- 定义自己的子命令
    main(args)              -- 子命令入口，返回退出码
"""

TOOLS = {
    "ftp": "tools.ftp.cli",
}
