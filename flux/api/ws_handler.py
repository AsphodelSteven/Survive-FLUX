import asyncio
import json
import logging
from fastapi import WebSocket, WebSocketDisconnect
from flux.state_machine import get_machine

log = logging.getLogger("flux.api.ws_handler")


class ConnectionManager:
    def __init__(self) -> None:
        self._connections: list[WebSocket] = []

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self._connections.append(ws)
        log.info("WS client connected (total=%d)", len(self._connections))

    def disconnect(self, ws: WebSocket) -> None:
        self._connections.remove(ws)
        log.info("WS client disconnected (total=%d)", len(self._connections))

    async def broadcast(self, data: dict) -> None:
        dead: list[WebSocket] = []
        payload = json.dumps(data)
        for ws in self._connections:
            try:
                await ws.send_text(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._connections.remove(ws)


manager = ConnectionManager()


async def ws_endpoint(websocket: WebSocket) -> None:
    await manager.connect(websocket)
    try:
        while True:
            try:
                msg = await asyncio.wait_for(websocket.receive_text(), timeout=0.1)
                data = json.loads(msg)
                if data.get("type") == "ping":
                    await websocket.send_text(json.dumps({"type": "pong"}))
            except asyncio.TimeoutError:
                pass
            except WebSocketDisconnect:
                break
    except Exception as e:
        log.debug("WS error: %s", e)
    finally:
        manager.disconnect(websocket)


async def broadcast_loop() -> None:
    while True:
        try:
            m = get_machine()
            if m and manager._connections:
                snapshot = m.full_snapshot()
                await manager.broadcast({"type": "snapshot", "data": snapshot})
        except Exception as e:
            log.debug("Broadcast error: %s", e)
        await asyncio.sleep(1.0)
