import asyncio
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import cast

from fastapi import WebSocket
from starlette.websockets import WebSocketDisconnect

from app.core.security import create_access_token
from app.models.campus import Campus
from app.models.enums import Role, SlotStatus
from app.models.restaurant import MenuItem, Restaurant
from app.models.slot import Slot
from app.models.user import User
from app.schemas.websocket import EventEnvelope, EventType
from app.websocket.manager import ConnectionManager, manager


def test_websocket_auth_envelope_broadcast_and_disconnect_cleanup(client, db) -> None:
    campus = Campus(
        name="WebSocket Campus",
        code="WS-CAMPUS",
        pickup_point_name="WebSocket Gate",
        is_active=True,
    )
    db.add(campus)
    db.flush()
    user = User(
        email="ws.student@example.test",
        full_name="WebSocket Student",
        hashed_password="unused",
        role=Role.STUDENT,
        campus_id=campus.id,
    )
    db.add(user)
    db.commit()
    token = create_access_token(str(user.id))

    ticket_response = client.post(
        "/api/v1/auth/ws-ticket",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert ticket_response.status_code == 200
    ticket = ticket_response.json()["ticket"]

    with client.websocket_connect(f"/api/v1/ws?ticket={ticket}") as websocket:
        assert websocket.receive_json() == {"type": "connected"}
        websocket.send_text("{malformed")
        assert websocket.receive_json() == {
            "type": "error",
            "detail": "Invalid subscription message",
        }
        websocket.send_json(
            {"action": "subscribe", "scope": "campus", "entity_id": campus.id}
        )
        assert websocket.receive_json() == {
            "type": "subscribed",
            "scope": "campus",
            "entity_id": campus.id,
        }
        websocket.send_json(
            {"action": "subscribe", "scope": "campus", "entity_id": campus.id + 1000}
        )
        assert websocket.receive_json() == {
            "type": "subscription_rejected",
            "scope": "campus",
            "entity_id": campus.id + 1000,
        }

        event = EventEnvelope(
            event_type=EventType.SLOT_CREATED,
            occurred_at=datetime.now(UTC),
            entity_id="slot-17",
            payload={"campus_id": campus.id},
        )
        client.portal.call(
            manager.broadcast,
            ("campus", str(campus.id)),
            event.model_dump(mode="json"),
        )
        received = EventEnvelope.model_validate_json(websocket.receive_text())
        assert received.event_id == event.event_id
        assert received.event_type == EventType.SLOT_CREATED
        assert received.entity_id == "slot-17"
        assert received.payload == {"campus_id": campus.id}

    async def get_connection_count() -> int:
        return manager.connection_count

    assert client.portal.call(get_connection_count) == 0


def test_websocket_ticket_is_single_use(client, db) -> None:
    campus = Campus(
        name="Ticket Campus",
        code="TICKET-CAMPUS",
        pickup_point_name="Ticket Gate",
        is_active=True,
    )
    db.add(campus)
    db.flush()
    user = User(
        email="ticket.student@example.test",
        full_name="Ticket Student",
        hashed_password="unused",
        role=Role.STUDENT,
        campus_id=campus.id,
    )
    db.add(user)
    db.commit()
    token = create_access_token(str(user.id))
    ticket_response = client.post(
        "/api/v1/auth/ws-ticket",
        headers={"Authorization": f"Bearer {token}"},
    )
    ticket = ticket_response.json()["ticket"]

    with client.websocket_connect(f"/api/v1/ws?ticket={ticket}") as websocket:
        assert websocket.receive_json() == {"type": "connected"}

    try:
        with client.websocket_connect(f"/api/v1/ws?ticket={ticket}") as websocket:
            websocket.receive_json()
    except WebSocketDisconnect as exc:
        assert exc.code == 4401
    else:
        raise AssertionError("A consumed WebSocket ticket must not be reusable")


def test_student_cannot_subscribe_to_another_students_order_room(client, db) -> None:
    campus = Campus(
        name="Order Room Campus",
        code="ORDER-ROOM",
        pickup_point_name="Order Room Gate",
        is_active=True,
    )
    db.add(campus)
    db.flush()
    restaurant = Restaurant(
        campus_id=campus.id,
        name="Order Room Restaurant",
        cuisine_type="Indian",
        base_delivery_fee=Decimal("10.00"),
        is_active=True,
    )
    student = User(
        email="order.owner@example.test",
        full_name="Order Owner",
        hashed_password="unused",
        role=Role.STUDENT,
        campus_id=campus.id,
    )
    other_student = User(
        email="order.visitor@example.test",
        full_name="Other Student",
        hashed_password="unused",
        role=Role.STUDENT,
        campus_id=campus.id,
    )
    db.add_all([restaurant, student, other_student])
    db.flush()
    now = datetime.now(UTC)
    slot = Slot(
        campus_id=campus.id,
        restaurant_id=restaurant.id,
        creator_id=student.id,
        status=SlotStatus.OPEN,
        duration_minutes=45,
        starts_at=now,
        expires_at=now + timedelta(minutes=45),
    )
    item = MenuItem(
        restaurant_id=restaurant.id,
        name="Private order item",
        description="Test item",
        price=Decimal("12.00"),
        is_available=True,
    )
    db.add_all([slot, item])
    db.commit()

    owner_headers = {
        "Authorization": f"Bearer {create_access_token(str(student.id))}"
    }
    assert client.post(
        f"/api/v1/slots/{slot.id}/join",
        headers=owner_headers,
    ).status_code == 200
    order_response = client.post(
        "/api/v1/orders",
        headers=owner_headers,
        json={"slot_id": slot.id, "items": [{"menu_item_id": item.id, "quantity": 1}]},
    )
    assert order_response.status_code == 201
    order_id = order_response.json()["id"]

    visitor_token = create_access_token(str(other_student.id))
    ticket_response = client.post(
        "/api/v1/auth/ws-ticket",
        headers={"Authorization": f"Bearer {visitor_token}"},
    )
    assert ticket_response.status_code == 200
    ticket = ticket_response.json()["ticket"]

    with client.websocket_connect(f"/api/v1/ws?ticket={ticket}") as websocket:
        assert websocket.receive_json() == {"type": "connected"}
        websocket.send_json(
            {"action": "subscribe", "scope": "order", "entity_id": order_id}
        )
        assert websocket.receive_json() == {
            "type": "subscription_rejected",
            "scope": "order",
            "entity_id": order_id,
        }


def test_failed_socket_does_not_interrupt_broadcast_or_remain_registered() -> None:
    class FakeSocket:
        def __init__(self, fails: bool) -> None:
            self.fails = fails
            self.messages: list[dict[str, object]] = []

        async def send_json(self, message: dict[str, object]) -> None:
            if self.fails:
                raise RuntimeError("socket is closed")
            self.messages.append(message)

    async def verify_broadcast() -> tuple[int, list[dict[str, object]]]:
        manager = ConnectionManager()
        dead_socket = cast(WebSocket, FakeSocket(fails=True))
        live_socket = cast(WebSocket, FakeSocket(fails=False))
        manager._socket_rooms[dead_socket] = {("campus", "3")}
        manager._socket_rooms[live_socket] = {("campus", "3")}
        manager._connections[("campus", "3")] = {dead_socket, live_socket}

        await manager.broadcast(("campus", "3"), {"type": "event"})
        return manager.connection_count, live_socket.messages

    remaining_connections, messages = asyncio.run(verify_broadcast())
    assert remaining_connections == 1
    assert messages == [{"type": "event"}]
