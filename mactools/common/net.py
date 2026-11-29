"""网络相关小工具。"""

from __future__ import annotations

import socket

_TEST_TARGETS = [
    ("223.5.5.5", 80),   # AliDNS
    ("119.29.29.29", 80),  # DNSPod
    ("8.8.8.8", 53),
]


def get_lan_ip() -> str:
    """返回本机局域网 IP（UDP connect 探测，不实际发包）。

    注意这是"出网方向"的地址；如果 Mac 有多个网卡，相机所在 Wi-Fi 的地址
    以系统设置里为准。取不到时回退 127.0.0.1。
    """
    for target in _TEST_TARGETS:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.settimeout(1.0)
                sock.connect(target)
                ip = sock.getsockname()[0]
            if ip and not ip.startswith("127."):
                return ip
        except OSError:
            continue
    try:
        return socket.gethostbyname(socket.gethostname())
    except OSError:
        return "127.0.0.1"
