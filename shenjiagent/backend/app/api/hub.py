"""把快照推给所有已连接的页面。"""

from __future__ import annotations

import asyncio

from fastapi import WebSocket


class Hub:
    def __init__(self) -> None:
        self._clients: set[WebSocket] = set()
        self._lock = asyncio.Lock()

    def add(self, socket: WebSocket) -> None:
        self._clients.add(socket)

    def discard(self, socket: WebSocket) -> None:
        self._clients.discard(socket)

    async def broadcast(self, message: dict) -> None:
        async with self._lock:
            dead: list[WebSocket] = []
            for socket in list(self._clients):
                try:
                    await socket.send_json(message)
                except Exception:
                    dead.append(socket)
            for socket in dead:
                self._clients.discard(socket)
