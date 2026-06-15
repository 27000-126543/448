from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query
from typing import Optional

from app.services.websocket_manager import websocket_manager

router = APIRouter(prefix="/ws", tags=["WebSocket实时推送"])


@router.websocket("")
async def websocket_endpoint(
    websocket: WebSocket,
    client_id: str = Query(...),
    client_type: str = Query(default="user"),
):
    await websocket_manager.connect(websocket, client_id, client_type)
    try:
        while True:
            data = await websocket.receive_json()
            if data.get("type") == "ping":
                await websocket.send_json({"type": "pong", "timestamp": __import__("datetime").datetime.utcnow().isoformat()})
            elif data.get("type") == "subscribe":
                channels = data.get("channels", [])
                await websocket.send_json({
                    "type": "subscribed",
                    "channels": channels,
                    "message": f"已订阅频道: {', '.join(channels)}"
                })
    except WebSocketDisconnect:
        websocket_manager.disconnect(client_id)


@router.post("/{client_id}/send")
async def send_personal_message(
    client_id: str,
    message: dict,
):
    await websocket_manager.send_personal_message(client_id, message)
    return {"code": 200, "message": "消息发送成功"}


@router.post("/broadcast")
async def broadcast_message(message: dict):
    await websocket_manager.broadcast(message)
    return {"code": 200, "message": "广播发送成功"}


@router.get("/connections")
async def get_connections():
    return {
        "code": 200,
        "data": {
            "total_connections": len(websocket_manager.active_connections),
            "clients": list(websocket_manager.active_connections.keys()),
        }
    }
