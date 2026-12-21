from enum import Enum


class Role(str, Enum):
    STUDENT = "STUDENT"
    RESTAURANT = "RESTAURANT"
    OPERATIONS = "OPERATIONS"


class SlotStatus(str, Enum):
    OPEN = "OPEN"
    LOCKED = "LOCKED"
    EXPIRED = "EXPIRED"
    CANCELLED = "CANCELLED"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"


class OrderStatus(str, Enum):
    PENDING_PAYMENT = "PENDING_PAYMENT"
    CONFIRMED = "CONFIRMED"
    CANCELLED = "CANCELLED"
    PREPARING = "PREPARING"
    READY = "READY"
    DISPATCHED = "DISPATCHED"
    ARRIVED = "ARRIVED"
    COLLECTED = "COLLECTED"


class PaymentStatus(str, Enum):
    PENDING = "PENDING"
    PAID = "PAID"
    REFUNDED = "REFUNDED"


class PaymentAttemptType(str, Enum):
    PAYMENT = "PAYMENT"
    REFUND = "REFUND"


class RefundKind(str, Enum):
    FULL = "FULL"
    ITEM_PARTIAL = "ITEM_PARTIAL"


class PaymentAttemptStatus(str, Enum):
    PENDING = "PENDING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"


class BatchStatus(str, Enum):
    CREATED = "CREATED"
    SUBMITTED = "SUBMITTED"
    ACCEPTED = "ACCEPTED"
    PREPARING = "PREPARING"
    READY = "READY"
    ASSIGNED = "ASSIGNED"
    DISPATCHED = "DISPATCHED"
    ARRIVED = "ARRIVED"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class AssignmentStatus(str, Enum):
    UNASSIGNED = "UNASSIGNED"
    ASSIGNED = "ASSIGNED"
    PICKED_UP = "PICKED_UP"
    IN_TRANSIT = "IN_TRANSIT"
    ARRIVED = "ARRIVED"
    COMPLETED = "COMPLETED"
