"""测试用的最小 Python 工具：原样回报收到的参数，返回固定退出码。"""

EXIT_CODE = 7


def main(argv):
    print(f"fake_tool argv: {argv}")
    return EXIT_CODE
