"""Estimates (EST-01..06). Money is integer tyiyn (1 KGS = 100 tyiyn, DATA-04)."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.models.enums import EstimateStatus
from app.schemas.common import ORMModel

MAX_MONEY_TYIYN = 10**12  # 10 billion KGS: generous, but keeps products far from BIGINT overflow
MAX_LINES = 100


class EstimateLineIn(BaseModel):
    description: str = Field(min_length=1, max_length=255)
    quantity: int = Field(gt=0, le=1_000_000)  # EST-01: positive quantity
    unit_price_tyiyn: int = Field(ge=0, le=MAX_MONEY_TYIYN)
    inventory_item_id: uuid.UUID | None = None


class EstimateIn(BaseModel):
    labor_minutes: int = Field(ge=0, le=100_000)
    labor_rate_per_hour_tyiyn: int = Field(ge=0, le=MAX_MONEY_TYIYN)
    lines: list[EstimateLineIn] = Field(default_factory=list, max_length=MAX_LINES)


class EstimateLineOut(ORMModel):
    id: uuid.UUID
    description: str
    quantity: int
    unit_price_tyiyn: int
    total_tyiyn: int
    inventory_item_id: uuid.UUID | None


class EstimateOut(ORMModel):
    id: uuid.UUID
    service_request_id: uuid.UUID
    version: int
    supersedes_id: uuid.UUID | None
    status: EstimateStatus
    currency: str
    labor_minutes: int
    labor_rate_per_hour_tyiyn: int
    labor_total_tyiyn: int
    materials_total_tyiyn: int
    total_tyiyn: int
    lines: list[EstimateLineOut]
    created_by_id: uuid.UUID | None
    created_at: datetime
    submitted_at: datetime | None
    decided_by_id: uuid.UUID | None
    decided_at: datetime | None
    decision_reason: str | None


class EstimateDecision(BaseModel):
    decision: Literal["APPROVE", "REJECT"]
    reason: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def _reason_for_rejection(self) -> "EstimateDecision":
        if self.decision == "REJECT" and not (self.reason or "").strip():
            raise ValueError("A reason is required to reject an estimate (EST-03)")
        return self


class EstimateWithdraw(BaseModel):
    reason: str = Field(min_length=1, max_length=2000)
