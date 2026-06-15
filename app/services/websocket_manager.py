from typing import Dict, Any
from fastapi import WebSocket
import logging

logger = logging.getLogger(__name__)


class ConnectionManager:

    def __init__(self):
        self.active_connections: Dict[str, Dict[str, Any]] = {}

    async def connect(self, websocket: WebSocket, client_id: str, client_type: str):
        await websocket.accept()
        self.active_connections[client_id] = {
            "websocket": websocket,
            "client_type": client_type,
        }
        logger.info(f"WebSocket connected: client_id={client_id}, client_type={client_type}")

    def disconnect(self, client_id: str):
        if client_id in self.active_connections:
            del self.active_connections[client_id]
            logger.info(f"WebSocket disconnected: client_id={client_id}")

    async def send_personal_message(self, client_id: str, message: Dict[str, Any]):
        connection = self.active_connections.get(client_id)
        if connection:
            try:
                await connection["websocket"].send_json(message)
            except Exception as e:
                logger.error(f"Failed to send message to client {client_id}: {e}")
                self.disconnect(client_id)

    async def broadcast(self, message: Dict[str, Any]):
        disconnected_clients = []
        for client_id, connection in self.active_connections.items():
            try:
                await connection["websocket"].send_json(message)
            except Exception as e:
                logger.error(f"Failed to broadcast to client {client_id}: {e}")
                disconnected_clients.append(client_id)
        for client_id in disconnected_clients:
            self.disconnect(client_id)

    async def close_all(self):
        for client_id in list(self.active_connections.keys()):
            connection = self.active_connections.get(client_id)
            if connection:
                try:
                    await connection["websocket"].close()
                except Exception:
                    pass
        self.active_connections.clear()
        logger.info("All WebSocket connections closed")


websocket_manager = ConnectionManager()
