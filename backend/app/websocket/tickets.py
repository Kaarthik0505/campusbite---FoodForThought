import secrets
import threading
import time

TICKET_TTL_SECONDS = 30


class WebSocketTicketStore:
    def __init__(self) -> None:
        self._tickets: dict[str, tuple[int, float]] = {}
        self._lock = threading.Lock()

    def issue(self, user_id: int) -> str:
        ticket = secrets.token_urlsafe(32)
        now = time.monotonic()
        with self._lock:
            self._remove_expired(now)
            self._tickets[ticket] = (user_id, now + TICKET_TTL_SECONDS)
        return ticket

    def consume(self, ticket: str) -> int | None:
        now = time.monotonic()
        with self._lock:
            record = self._tickets.pop(ticket, None)
            self._remove_expired(now)
        if record is None or record[1] <= now:
            return None
        return record[0]

    def _remove_expired(self, now: float) -> None:
        expired = [ticket for ticket, (_, expires_at) in self._tickets.items() if expires_at <= now]
        for ticket in expired:
            self._tickets.pop(ticket, None)


ticket_store = WebSocketTicketStore()
