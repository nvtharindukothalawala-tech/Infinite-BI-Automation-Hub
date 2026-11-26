"""Response schemas for delivery management."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel


DeliveryStatus = Literal[
    "BLOCKED",
    "PENDING",
    "PREPARED",
    "SENT",
]


class DeliveryResponse(BaseModel):

    delivery_key: str
    report_date: date
    run_id: int
    batch_id: str
    filename: str
    sha256: str

    report_status: str
    delivery_status: DeliveryStatus
    distribution_enabled: bool

    created_at_utc: datetime
    updated_at_utc: datetime

    prepared_at_utc: datetime | None
    sent_at_utc: datetime | None

    notification_status: str | None = None

    delivery_actions_enabled: bool = False


class DeliverySummary(BaseModel):

    blocked: int = 0
    pending: int = 0
    prepared: int = 0
    sent: int = 0


class DeliveryListResponse(BaseModel):

    total: int
    summary: DeliverySummary
    deliveries: list[DeliveryResponse]

    delivery_actions_enabled: bool = False
    automatic_whatsapp_sending: bool = False
