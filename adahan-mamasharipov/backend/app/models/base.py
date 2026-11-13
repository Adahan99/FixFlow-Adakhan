"""Shared model building blocks.

Conventions (DATA-02, DATA-03, DATA-04, DATA-05):
* every tenant-owned table carries ``organization_id`` NOT NULL (+ index) and a
  ``UNIQUE (organization_id, id)`` so children can use composite foreign keys that make
  cross-organization references impossible at the database level;
* timestamps are ``timestamptz`` (UTC); money is BIGINT tyiyn (1 KGS = 100 tyiyn).
"""

import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, declared_attr, mapped_column

from app.core.database import Base

CURRENCY = "KGS"


class IdMixin:
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class OrgOwned:
    """Adds ``organization_id`` NOT NULL + index to a tenant-owned table."""

    @declared_attr
    def organization_id(cls) -> Mapped[uuid.UUID]:
        return mapped_column(
            UUID(as_uuid=True),
            ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
            index=True,
        )


class TenantModel(Base, IdMixin, TimestampMixin, OrgOwned):
    """Abstract base for tenant-owned, mutable entities."""

    __abstract__ = True


def enum_col(enum_cls: type[enum.Enum], name: str, **kw: Any):
    """Portable enum stored as VARCHAR + CHECK (values are the enum *values*)."""
    return mapped_column(
        Enum(
            enum_cls,
            native_enum=False,
            create_constraint=True,
            name=name,
            length=32,
            values_callable=lambda e: [m.value for m in e],
        ),
        **kw,
    )


def org_unique(table: str) -> UniqueConstraint:
    """Target for composite foreign keys from tenant-owned children."""
    return UniqueConstraint("organization_id", "id", name=f"uq_{table}_org_id")


def org_fk(child_table: str, column: str, parent_table: str) -> ForeignKeyConstraint:
    """Composite FK (organization_id, <column>) -> parent (organization_id, id), RESTRICT."""
    return ForeignKeyConstraint(
        ["organization_id", column],
        [f"{parent_table}.organization_id", f"{parent_table}.id"],
        name=f"fk_{child_table}_{column}_org",
        ondelete="RESTRICT",
    )


def check(name: str, sqltext: str) -> CheckConstraint:
    return CheckConstraint(sqltext, name=name)
