"""页面通过 WebSocket 接收整份快照。"""

from __future__ import annotations

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

router = APIRouter()


@router.websocket("/ws")
async def stream(websocket: WebSocket) -> None:
    await websocket.accept()
    hub = websocket.app.state.hub
    engine = websocket.app.state.engine
    hub.add(websocket)
    try:
        await websocket.send_json({"type": "snapshot", "data": engine.view().model_dump(mode="json")})
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        hub.discard(websocket)
    except Exception:
        hub.discard(websocket)
