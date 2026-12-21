from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.enums import PaymentAttemptStatus, PaymentAttemptType, RefundKind
from app.schemas.common import ORMModel
from app.schemas.order import OrderRead


class PaymentOperationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PaymentAttemptRead(ORMModel):
    id: UUID
    order_id: int
    original_payment_attempt_id: UUID | None
    attempt_type: PaymentAttemptType
    amount: Decimal
    refund_kind: RefundKind | None
    status: PaymentAttemptStatus
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class OrderPaymentSummaryRead(BaseModel):
    order_id: int
    original_payment_amount: Decimal | None
    successful_refund_total: Decimal
    net_paid_amount: Decimal


class PaymentActionRead(BaseModel):
    attempt: PaymentAttemptRead
    order: OrderRead


class OrderCancellationRead(BaseModel):
    order: OrderRead
    refund_attempt: PaymentAttemptRead | None
