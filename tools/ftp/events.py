"""线程安全的传输事件总线：服务端回调与 Web UI 之间的消息通道。"""

from __future__ import annotations

import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Dict, List


@dataclass
class TransferEvent:
    id: int
    time: str          # 本地时间 HH:MM:SS
    kind: str          # received / incomplete / login / disconnect / client / info / error
    filename: str
    size: int          # 字节，未知为 0
    path: str
    message: str


class EventBus:
    """有界事件队列；消费者按 id 增量拉取（Web UI 轮询）或直接监听。"""

    def __init__(self, maxlen: int = 1000) -> None:
        self._events: deque = deque(maxlen=maxlen)
        self._lock = threading.Lock()
        self._next_id = 1

    def emit(
        self,
        kind: str,
        filename: str = "",
        size: int = 0,
        path: str = "",
        message: str = "",
    ) -> TransferEvent:
        event = TransferEvent(
            id=0,
            time=time.strftime("%H:%M:%S"),
            kind=kind,
            filename=filename,
            size=size,
            path=path,
            message=message,
        )
        with self._lock:
            event.id = self._next_id
            self._next_id += 1
            self._events.append(event)
        return event

    def after(self, last_id: int = 0) -> List[TransferEvent]:
        """返回 id > last_id 的事件。"""
        with self._lock:
            return [e for e in self._events if e.id > last_id]

    def to_dicts(self, events: List[TransferEvent]) -> List[Dict]:
        return [vars(e) for e in events]
