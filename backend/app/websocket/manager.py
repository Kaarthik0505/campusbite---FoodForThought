from collections.abc import Iterable

from fastapi import WebSocket
from starlette.websockets import WebSocketDisconnect


RoomKey = tuple[str, str]


class ConnectionManager:
    def __init__(self) -> None:
        self._connections: dict[RoomKey, set[WebSocket]] = {}
        self._socket_rooms: dict[WebSocket, set[RoomKey]] = {}

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self._socket_rooms.setdefault(websocket, set())

    def subscribe(self, room: RoomKey, websocket: WebSocket) -> None:
        if websocket not in self._socket_rooms:
            return
        self._connections.setdefault(room, set()).add(websocket)
        self._socket_rooms[websocket].add(room)

    def unsubscribe(self, room: RoomKey, websocket: WebSocket) -> None:
        room_connections = self._connections.get(room)
        if room_connections is not None:
            room_connections.discard(websocket)
            if not room_connections:
                self._connections.pop(room, None)
        socket_rooms = self._socket_rooms.get(websocket)
        if socket_rooms is not None:
            socket_rooms.discard(room)

    def disconnect(self, websocket: WebSocket) -> None:
        for room in tuple(self._socket_rooms.get(websocket, ())):
            self.unsubscribe(room, websocket)
        self._socket_rooms.pop(websocket, None)

    async def broadcast(self, room: RoomKey, message: dict[str, object]) -> None:
        await self.broadcast_rooms((room,), message)

    async def broadcast_rooms(
        self,
        rooms: Iterable[RoomKey],
        message: dict[str, object],
    ) -> bool:
        recipients = {
            socket
            for room in rooms
            for socket in self._connections.get(room, ())
        }
        delivered = False
        for websocket in recipients:
            try:
                await websocket.send_json(message)
                delivered = True
            except (WebSocketDisconnect, OSError, RuntimeError):
                self.disconnect(websocket)
        return delivered

    @property
    def active_rooms(self) -> set[RoomKey]:
        return set(self._connections)

    @property
    def connection_count(self) -> int:
        return len(self._socket_rooms)


manager = ConnectionManager()
