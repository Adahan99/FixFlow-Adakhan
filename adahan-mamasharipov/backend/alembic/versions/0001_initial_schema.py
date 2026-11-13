"""initial schema

Revision ID: 0001
Revises:
Create Date: 2026-11-13 06:26:12.899289

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Needed for the technician-overlap EXCLUDE constraint on (uuid =, tstzrange &&) (SCHED-04).
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    op.create_table(
        "audit_events",
        sa.Column("organization_id", sa.UUID(), nullable=True),
        sa.Column("actor_id", sa.UUID(), nullable=True),
        sa.Column("action", sa.String(length=100), nullable=False),
        sa.Column("entity_type", sa.String(length=100), nullable=False),
        sa.Column("entity_id", sa.String(length=100), nullable=True),
        sa.Column("before", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("after", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("ip_address", sa.String(length=64), nullable=True),
        sa.Column("request_id", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_events")),
    )
    op.create_index(op.f("ix_audit_events_actor_id"), "audit_events", ["actor_id"], unique=False)
    op.create_index(
        op.f("ix_audit_events_organization_id"), "audit_events", ["organization_id"], unique=False
    )
    op.create_index(
        "ix_audit_org_created", "audit_events", ["organization_id", "created_at"], unique=False
    )
    op.create_table(
        "login_attempts",
        sa.Column("email_key", sa.String(length=255), nullable=False),
        sa.Column("ip_address", sa.String(length=64), nullable=True),
        sa.Column("succeeded", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_login_attempts")),
    )
    op.create_index(
        "ix_login_attempts_email_created",
        "login_attempts",
        ["email_key", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_login_attempts_ip_created", "login_attempts", ["ip_address", "created_at"], unique=False
    )
    op.create_table(
        "organizations",
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("currency = 'KGS'", name=op.f("ck_organizations_currency_kgs")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_organizations")),
    )
    op.create_table(
        "users",
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("disabled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("email = lower(email)", name=op.f("ck_users_email_lowercase")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
    )
    op.create_index(
        "uq_users_email_lower", "users", [sa.literal_column("lower(email)")], unique=True
    )
    op.create_table(
        "auth_sessions",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("refresh_token_hash", sa.String(length=64), nullable=False),
        sa.Column("previous_refresh_token_hash", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_reason", sa.String(length=64), nullable=True),
        sa.Column("ip_address", sa.String(length=64), nullable=True),
        sa.Column("user_agent", sa.String(length=255), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_auth_sessions_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_auth_sessions")),
        sa.UniqueConstraint("refresh_token_hash", name=op.f("uq_auth_sessions_refresh_token_hash")),
    )
    op.create_index(
        op.f("ix_auth_sessions_previous_refresh_token_hash"),
        "auth_sessions",
        ["previous_refresh_token_hash"],
        unique=False,
    )
    op.create_index(
        "ix_auth_sessions_user_active", "auth_sessions", ["user_id", "revoked_at"], unique=False
    )
    op.create_table(
        "idempotency_keys",
        sa.Column("actor_id", sa.UUID(), nullable=False),
        sa.Column("scope", sa.String(length=100), nullable=False),
        sa.Column("key", sa.String(length=128), nullable=False),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("response_status", sa.Integer(), nullable=True),
        sa.Column("response_body", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
            name=op.f("fk_idempotency_keys_actor_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_idempotency_keys_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_idempotency_keys")),
        sa.UniqueConstraint(
            "organization_id", "actor_id", "scope", "key", name="uq_idempotency_scope_key"
        ),
    )
    op.create_index(
        op.f("ix_idempotency_keys_organization_id"),
        "idempotency_keys",
        ["organization_id"],
        unique=False,
    )
    op.create_table(
        "inventory_items",
        sa.Column("code", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("unit", sa.String(length=32), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("reorder_threshold", sa.Integer(), nullable=False),
        sa.Column("unit_price_tyiyn", sa.BigInteger(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.CheckConstraint("quantity >= 0", name=op.f("ck_inventory_items_quantity_non_negative")),
        sa.CheckConstraint(
            "reorder_threshold >= 0", name=op.f("ck_inventory_items_threshold_non_negative")
        ),
        sa.CheckConstraint(
            "unit_price_tyiyn >= 0", name=op.f("ck_inventory_items_price_non_negative")
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_inventory_items_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_inventory_items")),
        sa.UniqueConstraint("organization_id", "code", name="uq_inventory_org_code"),
        sa.UniqueConstraint("organization_id", "id", name="uq_inventory_items_org_id"),
    )
    op.create_index(
        op.f("ix_inventory_items_organization_id"),
        "inventory_items",
        ["organization_id"],
        unique=False,
    )
    op.create_table(
        "organization_holidays",
        sa.Column("holiday_date", sa.Date(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_organization_holidays_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_organization_holidays")),
        sa.UniqueConstraint("organization_id", "holiday_date", name="uq_holiday_org_date"),
        sa.UniqueConstraint("organization_id", "id", name="uq_organization_holidays_org_id"),
    )
    op.create_index(
        op.f("ix_organization_holidays_organization_id"),
        "organization_holidays",
        ["organization_id"],
        unique=False,
    )
    op.create_table(
        "organization_memberships",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column(
            "role",
            sa.Enum(
                "CUSTOMER",
                "DISPATCHER",
                "ORG_ADMIN",
                "TECHNICIAN",
                name="role",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_organization_memberships_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_organization_memberships_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_organization_memberships")),
        sa.UniqueConstraint("organization_id", "id", name="uq_organization_memberships_org_id"),
        sa.UniqueConstraint("organization_id", "user_id", name="uq_membership_org_user"),
    )
    op.create_index(
        op.f("ix_organization_memberships_organization_id"),
        "organization_memberships",
        ["organization_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_organization_memberships_user_id"),
        "organization_memberships",
        ["user_id"],
        unique=False,
    )
    op.create_table(
        "organization_working_hours",
        sa.Column("weekday", sa.SmallInteger(), nullable=False),
        sa.Column("open_time", sa.Time(), nullable=False),
        sa.Column("close_time", sa.Time(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.CheckConstraint(
            "close_time > open_time", name=op.f("ck_organization_working_hours_close_after_open")
        ),
        sa.CheckConstraint(
            "weekday BETWEEN 0 AND 6", name=op.f("ck_organization_working_hours_weekday_range")
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_organization_working_hours_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_organization_working_hours")),
        sa.UniqueConstraint("organization_id", "id", name="uq_organization_working_hours_org_id"),
        sa.UniqueConstraint(
            "organization_id", "weekday", "open_time", name="uq_working_hours_org_day_open"
        ),
    )
    op.create_index(
        op.f("ix_organization_working_hours_organization_id"),
        "organization_working_hours",
        ["organization_id"],
        unique=False,
    )
    op.create_table(
        "properties",
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("address", sa.Text(), nullable=False),
        sa.Column("contact_instructions", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_by_id", sa.UUID(), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by_id"],
            ["users.id"],
            name=op.f("fk_properties_created_by_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_properties_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_properties")),
        sa.UniqueConstraint("organization_id", "id", name="uq_properties_org_id"),
    )
    op.create_index(
        op.f("ix_properties_organization_id"), "properties", ["organization_id"], unique=False
    )
    op.create_table(
        "service_categories",
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("standard_duration_minutes", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.CheckConstraint(
            "standard_duration_minutes > 0", name=op.f("ck_service_categories_duration_positive")
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_service_categories_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_service_categories")),
        sa.UniqueConstraint("organization_id", "id", name="uq_service_categories_org_id"),
        sa.UniqueConstraint("organization_id", "name", name="uq_categories_org_name"),
    )
    op.create_index(
        op.f("ix_service_categories_organization_id"),
        "service_categories",
        ["organization_id"],
        unique=False,
    )
    op.create_table(
        "skills",
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_skills_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_skills")),
        sa.UniqueConstraint("organization_id", "id", name="uq_skills_org_id"),
        sa.UniqueConstraint("organization_id", "name", name="uq_skills_org_name"),
    )
    op.create_index(op.f("ix_skills_organization_id"), "skills", ["organization_id"], unique=False)
    op.create_table(
        "assets",
        sa.Column("property_id", sa.UUID(), nullable=False),
        sa.Column("code", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("asset_type", sa.String(length=100), nullable=False),
        sa.Column("serial_number", sa.String(length=100), nullable=True),
        sa.Column("installed_on", sa.Date(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "ACTIVE",
                "OUT_OF_SERVICE",
                "RETIRED",
                name="asset_status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id", "property_id"],
            ["properties.organization_id", "properties.id"],
            name="fk_assets_property_id_org",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_assets_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_assets")),
        sa.UniqueConstraint("organization_id", "code", name="uq_assets_org_code"),
        sa.UniqueConstraint("organization_id", "id", name="uq_assets_org_id"),
    )
    op.create_index(op.f("ix_assets_organization_id"), "assets", ["organization_id"], unique=False)
    op.create_index(op.f("ix_assets_property_id"), "assets", ["property_id"], unique=False)
    op.create_table(
        "category_required_skills",
        sa.Column("category_id", sa.UUID(), nullable=False),
        sa.Column("skill_id", sa.UUID(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id", "category_id"],
            ["service_categories.organization_id", "service_categories.id"],
            name="fk_category_required_skills_category_id_org",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "skill_id"],
            ["skills.organization_id", "skills.id"],
            name="fk_category_required_skills_skill_id_org",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_category_required_skills_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_category_required_skills")),
        sa.UniqueConstraint("category_id", "skill_id", name="uq_category_skill"),
        sa.UniqueConstraint("organization_id", "id", name="uq_category_required_skills_org_id"),
    )
    op.create_index(
        op.f("ix_category_required_skills_organization_id"),
        "category_required_skills",
        ["organization_id"],
        unique=False,
    )
    op.create_table(
        "inventory_adjustments",
        sa.Column("inventory_item_id", sa.UUID(), nullable=False),
        sa.Column("delta", sa.Integer(), nullable=False),
        sa.Column("quantity_after", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(length=255), nullable=False),
        sa.Column("actor_id", sa.UUID(), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.CheckConstraint("delta <> 0", name=op.f("ck_inventory_adjustments_delta_non_zero")),
        sa.CheckConstraint(
            "quantity_after >= 0", name=op.f("ck_inventory_adjustments_quantity_after_non_negative")
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
            name=op.f("fk_inventory_adjustments_actor_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "inventory_item_id"],
            ["inventory_items.organization_id", "inventory_items.id"],
            name="fk_inventory_adjustments_inventory_item_id_org",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_inventory_adjustments_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_inventory_adjustments")),
        sa.UniqueConstraint("organization_id", "id", name="uq_inventory_adjustments_org_id"),
    )
    op.create_index(
        op.f("ix_inventory_adjustments_inventory_item_id"),
        "inventory_adjustments",
        ["inventory_item_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_inventory_adjustments_organization_id"),
        "inventory_adjustments",
        ["organization_id"],
        unique=False,
    )
    op.create_table(
        "property_customers",
        sa.Column("property_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id", "property_id"],
            ["properties.organization_id", "properties.id"],
            name="fk_property_customers_property_id_org",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "user_id"],
            ["organization_memberships.organization_id", "organization_memberships.user_id"],
            name="fk_property_customers_membership",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_property_customers_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_property_customers")),
        sa.UniqueConstraint("organization_id", "id", name="uq_property_customers_org_id"),
        sa.UniqueConstraint("property_id", "user_id", name="uq_property_customer"),
    )
    op.create_index(
        op.f("ix_property_customers_organization_id"),
        "property_customers",
        ["organization_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_property_customers_user_id"), "property_customers", ["user_id"], unique=False
    )
    op.create_table(
        "technician_profiles",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("phone", sa.String(length=64), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id", "user_id"],
            ["organization_memberships.organization_id", "organization_memberships.user_id"],
            name="fk_technician_profiles_membership",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_technician_profiles_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_technician_profiles")),
        sa.UniqueConstraint("organization_id", "id", name="uq_technician_profiles_org_id"),
        sa.UniqueConstraint("organization_id", "user_id", name="uq_technician_org_user"),
    )
    op.create_index(
        op.f("ix_technician_profiles_organization_id"),
        "technician_profiles",
        ["organization_id"],
        unique=False,
    )
    op.create_table(
        "maintenance_plans",
        sa.Column("asset_id", sa.UUID(), nullable=False),
        sa.Column("category_id", sa.UUID(), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column(
            "priority",
            sa.Enum(
                "LOW",
                "NORMAL",
                "HIGH",
                name="plan_priority",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("first_date", sa.Date(), nullable=False),
        sa.Column(
            "recurrence",
            sa.Enum(
                "WEEKLY",
                "MONTHLY",
                name="recurrence",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_by_id", sa.UUID(), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by_id"],
            ["users.id"],
            name=op.f("fk_maintenance_plans_created_by_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "asset_id"],
            ["assets.organization_id", "assets.id"],
            name="fk_maintenance_plans_asset_id_org",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "category_id"],
            ["service_categories.organization_id", "service_categories.id"],
            name="fk_maintenance_plans_category_id_org",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_maintenance_plans_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_maintenance_plans")),
        sa.UniqueConstraint("organization_id", "id", name="uq_maintenance_plans_org_id"),
    )
    op.create_index(
        op.f("ix_maintenance_plans_asset_id"), "maintenance_plans", ["asset_id"], unique=False
    )
    op.create_index(
        op.f("ix_maintenance_plans_organization_id"),
        "maintenance_plans",
        ["organization_id"],
        unique=False,
    )
    op.create_table(
        "technician_availability",
        sa.Column("technician_profile_id", sa.UUID(), nullable=False),
        sa.Column("weekday", sa.SmallInteger(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.CheckConstraint(
            "end_time > start_time", name=op.f("ck_technician_availability_end_after_start")
        ),
        sa.CheckConstraint(
            "weekday BETWEEN 0 AND 6", name=op.f("ck_technician_availability_weekday_range")
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "technician_profile_id"],
            ["technician_profiles.organization_id", "technician_profiles.id"],
            name="fk_technician_availability_technician_profile_id_org",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_technician_availability_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_technician_availability")),
        sa.UniqueConstraint("organization_id", "id", name="uq_technician_availability_org_id"),
    )
    op.create_index(
        op.f("ix_technician_availability_organization_id"),
        "technician_availability",
        ["organization_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_technician_availability_technician_profile_id"),
        "technician_availability",
        ["technician_profile_id"],
        unique=False,
    )
    op.create_table(
        "technician_skills",
        sa.Column("technician_profile_id", sa.UUID(), nullable=False),
        sa.Column("skill_id", sa.UUID(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id", "skill_id"],
            ["skills.organization_id", "skills.id"],
            name="fk_technician_skills_skill_id_org",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "technician_profile_id"],
            ["technician_profiles.organization_id", "technician_profiles.id"],
            name="fk_technician_skills_technician_profile_id_org",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_technician_skills_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_technician_skills")),
        sa.UniqueConstraint("organization_id", "id", name="uq_technician_skills_org_id"),
        sa.UniqueConstraint("technician_profile_id", "skill_id", name="uq_technician_skill"),
    )
    op.create_index(
        op.f("ix_technician_skills_organization_id"),
        "technician_skills",
        ["organization_id"],
        unique=False,
    )
    op.create_table(
        "technician_time_off",
        sa.Column("technician_profile_id", sa.UUID(), nullable=False),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reason", sa.String(length=255), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.CheckConstraint(
            "end_at > start_at", name=op.f("ck_technician_time_off_end_after_start")
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "technician_profile_id"],
            ["technician_profiles.organization_id", "technician_profiles.id"],
            name="fk_technician_time_off_technician_profile_id_org",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_technician_time_off_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_technician_time_off")),
        sa.UniqueConstraint("organization_id", "id", name="uq_technician_time_off_org_id"),
    )
    op.create_index(
        op.f("ix_technician_time_off_organization_id"),
        "technician_time_off",
        ["organization_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_technician_time_off_technician_profile_id"),
        "technician_time_off",
        ["technician_profile_id"],
        unique=False,
    )
    op.create_table(
        "service_requests",
        sa.Column("customer_id", sa.UUID(), nullable=False),
        sa.Column("category_id", sa.UUID(), nullable=False),
        sa.Column("property_id", sa.UUID(), nullable=False),
        sa.Column("asset_id", sa.UUID(), nullable=True),
        sa.Column("duplicate_of_id", sa.UUID(), nullable=True),
        sa.Column("maintenance_plan_id", sa.UUID(), nullable=True),
        sa.Column("maintenance_event_date", sa.Date(), nullable=True),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column(
            "priority",
            sa.Enum(
                "LOW",
                "NORMAL",
                "HIGH",
                name="request_priority",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "SUBMITTED",
                "TRIAGED",
                "SCHEDULED",
                "ACCEPTED",
                "IN_PROGRESS",
                "COMPLETED",
                "CLOSED",
                "CANCELED",
                "BLOCKED",
                "REOPENED",
                name="request_status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("desired_window_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("desired_window_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sla_budget_minutes", sa.Integer(), nullable=False),
        sa.Column("sla_due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sla_final_status", sa.String(length=16), nullable=True),
        sa.Column("escalated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.CheckConstraint(
            "char_length(description) BETWEEN 20 AND 3000",
            name=op.f("ck_service_requests_description_length"),
        ),
        sa.CheckConstraint(
            "char_length(title) BETWEEN 5 AND 120", name=op.f("ck_service_requests_title_length")
        ),
        sa.CheckConstraint(
            "desired_window_end IS NULL OR desired_window_start IS NULL OR desired_window_end > desired_window_start",
            name=op.f("ck_service_requests_desired_window_order"),
        ),
        sa.CheckConstraint(
            "duplicate_of_id IS NULL OR duplicate_of_id <> id",
            name=op.f("ck_service_requests_not_own_duplicate"),
        ),
        sa.CheckConstraint(
            "sla_budget_minutes > 0", name=op.f("ck_service_requests_sla_budget_positive")
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "asset_id"],
            ["assets.organization_id", "assets.id"],
            name="fk_service_requests_asset_id_org",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "category_id"],
            ["service_categories.organization_id", "service_categories.id"],
            name="fk_service_requests_category_id_org",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "customer_id"],
            ["organization_memberships.organization_id", "organization_memberships.user_id"],
            name="fk_service_requests_customer_membership",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "duplicate_of_id"],
            ["service_requests.organization_id", "service_requests.id"],
            name="fk_service_requests_duplicate_of_id_org",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "maintenance_plan_id"],
            ["maintenance_plans.organization_id", "maintenance_plans.id"],
            name="fk_service_requests_maintenance_plan_id_org",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "property_id"],
            ["properties.organization_id", "properties.id"],
            name="fk_service_requests_property_id_org",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_service_requests_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_service_requests")),
        sa.UniqueConstraint(
            "maintenance_plan_id", "maintenance_event_date", name="uq_requests_plan_event"
        ),
        sa.UniqueConstraint("organization_id", "id", name="uq_service_requests_org_id"),
    )
    op.create_index(
        "ix_requests_org_created",
        "service_requests",
        ["organization_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_requests_org_sla_due",
        "service_requests",
        ["organization_id", "sla_due_at"],
        unique=False,
    )
    op.create_index(
        "ix_requests_org_status", "service_requests", ["organization_id", "status"], unique=False
    )
    op.create_index(
        op.f("ix_service_requests_asset_id"), "service_requests", ["asset_id"], unique=False
    )
    op.create_index(
        op.f("ix_service_requests_customer_id"), "service_requests", ["customer_id"], unique=False
    )
    op.create_index(
        op.f("ix_service_requests_organization_id"),
        "service_requests",
        ["organization_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_service_requests_property_id"), "service_requests", ["property_id"], unique=False
    )
    op.create_table(
        "asset_service_history",
        sa.Column("asset_id", sa.UUID(), nullable=False),
        sa.Column("service_request_id", sa.UUID(), nullable=True),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id", "asset_id"],
            ["assets.organization_id", "assets.id"],
            name="fk_asset_service_history_asset_id_org",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "service_request_id"],
            ["service_requests.organization_id", "service_requests.id"],
            name="fk_asset_service_history_service_request_id_org",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_asset_service_history_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_asset_service_history")),
        sa.UniqueConstraint("organization_id", "id", name="uq_asset_service_history_org_id"),
    )
    op.create_index(
        op.f("ix_asset_service_history_asset_id"),
        "asset_service_history",
        ["asset_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_asset_service_history_organization_id"),
        "asset_service_history",
        ["organization_id"],
        unique=False,
    )
    op.create_table(
        "assignments",
        sa.Column("service_request_id", sa.UUID(), nullable=False),
        sa.Column("technician_profile_id", sa.UUID(), nullable=False),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "SCHEDULED",
                "ACCEPTED",
                "IN_PROGRESS",
                "BLOCKED",
                "COMPLETED",
                "DECLINED",
                "CANCELED",
                name="assignment_status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("created_by_id", sa.UUID(), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        postgresql.ExcludeConstraint(
            (sa.column("technician_profile_id"), "="),
            (sa.text("tstzrange(start_at, end_at, '[)')"), "&&"),
            where=sa.text("status IN ('SCHEDULED','ACCEPTED','IN_PROGRESS','BLOCKED')"),
            using="gist",
            name="ex_assignments_technician_no_overlap",
        ),
        sa.CheckConstraint(
            "end_at - start_at >= interval '30 minutes'",
            name=op.f("ck_assignments_min_duration_30m"),
        ),
        sa.CheckConstraint("end_at > start_at", name=op.f("ck_assignments_end_after_start")),
        sa.ForeignKeyConstraint(
            ["created_by_id"],
            ["users.id"],
            name=op.f("fk_assignments_created_by_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "service_request_id"],
            ["service_requests.organization_id", "service_requests.id"],
            name="fk_assignments_service_request_id_org",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "technician_profile_id"],
            ["technician_profiles.organization_id", "technician_profiles.id"],
            name="fk_assignments_technician_profile_id_org",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_assignments_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_assignments")),
        sa.UniqueConstraint("organization_id", "id", name="uq_assignments_org_id"),
    )
    op.create_index(
        "ix_assignments_org_start", "assignments", ["organization_id", "start_at"], unique=False
    )
    op.create_index(
        op.f("ix_assignments_organization_id"), "assignments", ["organization_id"], unique=False
    )
    op.create_index(
        op.f("ix_assignments_service_request_id"),
        "assignments",
        ["service_request_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_assignments_technician_profile_id"),
        "assignments",
        ["technician_profile_id"],
        unique=False,
    )
    op.create_index(
        "uq_assignments_one_active_per_request",
        "assignments",
        ["service_request_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('SCHEDULED','ACCEPTED','IN_PROGRESS','BLOCKED')"),
    )
    op.create_table(
        "estimates",
        sa.Column("service_request_id", sa.UUID(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("supersedes_id", sa.UUID(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "DRAFT",
                "AWAITING_APPROVAL",
                "APPROVED",
                "REJECTED",
                "SUPERSEDED",
                name="estimate_status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("labor_minutes", sa.Integer(), nullable=False),
        sa.Column("labor_rate_per_hour_tyiyn", sa.BigInteger(), nullable=False),
        sa.Column("labor_total_tyiyn", sa.BigInteger(), nullable=False),
        sa.Column("materials_total_tyiyn", sa.BigInteger(), nullable=False),
        sa.Column("total_tyiyn", sa.BigInteger(), nullable=False),
        sa.Column("created_by_id", sa.UUID(), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decided_by_id", sa.UUID(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_reason", sa.Text(), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.CheckConstraint("currency = 'KGS'", name=op.f("ck_estimates_currency_kgs")),
        sa.CheckConstraint(
            "labor_minutes >= 0 AND labor_rate_per_hour_tyiyn >= 0",
            name=op.f("ck_estimates_labor_non_negative"),
        ),
        sa.CheckConstraint(
            "total_tyiyn = labor_total_tyiyn + materials_total_tyiyn AND labor_total_tyiyn >= 0 AND materials_total_tyiyn >= 0",
            name=op.f("ck_estimates_totals_consistent"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by_id"],
            ["users.id"],
            name=op.f("fk_estimates_created_by_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["decided_by_id"],
            ["users.id"],
            name=op.f("fk_estimates_decided_by_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "service_request_id"],
            ["service_requests.organization_id", "service_requests.id"],
            name="fk_estimates_service_request_id_org",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "supersedes_id"],
            ["estimates.organization_id", "estimates.id"],
            name="fk_estimates_supersedes_id_org",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_estimates_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_estimates")),
        sa.UniqueConstraint("organization_id", "id", name="uq_estimates_org_id"),
        sa.UniqueConstraint("service_request_id", "version", name="uq_estimates_request_version"),
    )
    op.create_index(
        op.f("ix_estimates_organization_id"), "estimates", ["organization_id"], unique=False
    )
    op.create_index(
        op.f("ix_estimates_service_request_id"), "estimates", ["service_request_id"], unique=False
    )
    op.create_index(
        "uq_estimates_one_open_per_request",
        "estimates",
        ["service_request_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('DRAFT','AWAITING_APPROVAL')"),
    )
    op.create_table(
        "feedback",
        sa.Column("service_request_id", sa.UUID(), nullable=False),
        sa.Column("customer_id", sa.UUID(), nullable=False),
        sa.Column("rating", sa.SmallInteger(), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.CheckConstraint("rating BETWEEN 1 AND 5", name=op.f("ck_feedback_rating_range")),
        sa.ForeignKeyConstraint(
            ["organization_id", "customer_id"],
            ["organization_memberships.organization_id", "organization_memberships.user_id"],
            name="fk_feedback_customer_membership",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "service_request_id"],
            ["service_requests.organization_id", "service_requests.id"],
            name="fk_feedback_service_request_id_org",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_feedback_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_feedback")),
        sa.UniqueConstraint("organization_id", "id", name="uq_feedback_org_id"),
        sa.UniqueConstraint("service_request_id", name="uq_feedback_request"),
    )
    op.create_index(
        op.f("ix_feedback_organization_id"), "feedback", ["organization_id"], unique=False
    )
    op.create_table(
        "material_usages",
        sa.Column("client_command_id", sa.UUID(), nullable=False),
        sa.Column("service_request_id", sa.UUID(), nullable=False),
        sa.Column("inventory_item_id", sa.UUID(), nullable=False),
        sa.Column("technician_profile_id", sa.UUID(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price_snapshot_tyiyn", sa.BigInteger(), nullable=False),
        sa.Column("total_tyiyn", sa.BigInteger(), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.CheckConstraint("quantity > 0", name=op.f("ck_material_usages_quantity_positive")),
        sa.CheckConstraint(
            "total_tyiyn = quantity * unit_price_snapshot_tyiyn",
            name=op.f("ck_material_usages_total_consistent"),
        ),
        sa.CheckConstraint(
            "unit_price_snapshot_tyiyn >= 0", name=op.f("ck_material_usages_snapshot_non_negative")
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "inventory_item_id"],
            ["inventory_items.organization_id", "inventory_items.id"],
            name="fk_material_usages_inventory_item_id_org",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "service_request_id"],
            ["service_requests.organization_id", "service_requests.id"],
            name="fk_material_usages_service_request_id_org",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "technician_profile_id"],
            ["technician_profiles.organization_id", "technician_profiles.id"],
            name="fk_material_usages_technician_profile_id_org",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_material_usages_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_material_usages")),
        sa.UniqueConstraint(
            "organization_id", "client_command_id", name="uq_material_usage_command"
        ),
        sa.UniqueConstraint("organization_id", "id", name="uq_material_usages_org_id"),
    )
    op.create_index(
        op.f("ix_material_usages_organization_id"),
        "material_usages",
        ["organization_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_material_usages_service_request_id"),
        "material_usages",
        ["service_request_id"],
        unique=False,
    )
    op.create_table(
        "notifications",
        sa.Column("recipient_id", sa.UUID(), nullable=False),
        sa.Column(
            "type",
            sa.Enum(
                "ASSIGNMENT",
                "TECHNICIAN_DECLINED",
                "ESTIMATE_SUBMITTED",
                "ESTIMATE_DECISION",
                "COMPLETION",
                "REOPENED",
                "SLA_OVERDUE",
                name="notification_type",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("service_request_id", sa.UUID(), nullable=True),
        sa.Column("dedupe_key", sa.String(length=128), nullable=True),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id", "recipient_id"],
            ["organization_memberships.organization_id", "organization_memberships.user_id"],
            name="fk_notifications_recipient_membership",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "service_request_id"],
            ["service_requests.organization_id", "service_requests.id"],
            name="fk_notifications_service_request_id_org",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_notifications_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notifications")),
        sa.UniqueConstraint("organization_id", "dedupe_key", name="uq_notifications_dedupe"),
        sa.UniqueConstraint("organization_id", "id", name="uq_notifications_org_id"),
    )
    op.create_index(
        op.f("ix_notifications_organization_id"), "notifications", ["organization_id"], unique=False
    )
    op.create_index(
        "ix_notifications_recipient_read",
        "notifications",
        ["recipient_id", "read_at"],
        unique=False,
    )
    op.create_table(
        "request_status_history",
        sa.Column("service_request_id", sa.UUID(), nullable=False),
        sa.Column(
            "from_status",
            sa.Enum(
                "SUBMITTED",
                "TRIAGED",
                "SCHEDULED",
                "ACCEPTED",
                "IN_PROGRESS",
                "COMPLETED",
                "CLOSED",
                "CANCELED",
                "BLOCKED",
                "REOPENED",
                name="history_from_status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=True,
        ),
        sa.Column(
            "to_status",
            sa.Enum(
                "SUBMITTED",
                "TRIAGED",
                "SCHEDULED",
                "ACCEPTED",
                "IN_PROGRESS",
                "COMPLETED",
                "CLOSED",
                "CANCELED",
                "BLOCKED",
                "REOPENED",
                name="history_to_status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("actor_id", sa.UUID(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
            name=op.f("fk_request_status_history_actor_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "service_request_id"],
            ["service_requests.organization_id", "service_requests.id"],
            name="fk_request_status_history_service_request_id_org",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_request_status_history_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_request_status_history")),
        sa.UniqueConstraint("organization_id", "id", name="uq_request_status_history_org_id"),
    )
    op.create_index(
        op.f("ix_request_status_history_organization_id"),
        "request_status_history",
        ["organization_id"],
        unique=False,
    )
    op.create_index(
        "ix_status_history_request_created",
        "request_status_history",
        ["service_request_id", "created_at"],
        unique=False,
    )
    op.create_table(
        "sla_events",
        sa.Column("service_request_id", sa.UUID(), nullable=False),
        sa.Column(
            "kind",
            sa.Enum(
                "STARTED",
                "PAUSED",
                "RESUMED",
                "PRIORITY_CHANGED",
                "COMPLETED",
                "ESCALATED",
                name="sla_event_kind",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("data", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id", "service_request_id"],
            ["service_requests.organization_id", "service_requests.id"],
            name="fk_sla_events_service_request_id_org",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_sla_events_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sla_events")),
        sa.UniqueConstraint("organization_id", "id", name="uq_sla_events_org_id"),
    )
    op.create_index(
        op.f("ix_sla_events_organization_id"), "sla_events", ["organization_id"], unique=False
    )
    op.create_index(
        "ix_sla_events_request_time",
        "sla_events",
        ["service_request_id", "occurred_at"],
        unique=False,
    )
    op.create_index(
        "uq_sla_events_one_escalation",
        "sla_events",
        ["service_request_id"],
        unique=True,
        postgresql_where=sa.text("kind = 'ESCALATED'"),
    )
    op.create_table(
        "work_notes",
        sa.Column("service_request_id", sa.UUID(), nullable=False),
        sa.Column("author_id", sa.UUID(), nullable=False),
        sa.Column(
            "visibility",
            sa.Enum(
                "PUBLIC",
                "INTERNAL",
                name="note_visibility",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("client_command_id", sa.UUID(), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.CheckConstraint(
            "char_length(btrim(body)) > 0", name=op.f("ck_work_notes_body_not_blank")
        ),
        sa.ForeignKeyConstraint(
            ["author_id"],
            ["users.id"],
            name=op.f("fk_work_notes_author_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "service_request_id"],
            ["service_requests.organization_id", "service_requests.id"],
            name="fk_work_notes_service_request_id_org",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_work_notes_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_work_notes")),
        sa.UniqueConstraint("organization_id", "client_command_id", name="uq_work_notes_command"),
        sa.UniqueConstraint("organization_id", "id", name="uq_work_notes_org_id"),
    )
    op.create_index(
        op.f("ix_work_notes_organization_id"), "work_notes", ["organization_id"], unique=False
    )
    op.create_index(
        "ix_work_notes_request_created",
        "work_notes",
        ["service_request_id", "created_at"],
        unique=False,
    )
    op.create_table(
        "estimate_lines",
        sa.Column("estimate_id", sa.UUID(), nullable=False),
        sa.Column("inventory_item_id", sa.UUID(), nullable=True),
        sa.Column("description", sa.String(length=255), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price_tyiyn", sa.BigInteger(), nullable=False),
        sa.Column("total_tyiyn", sa.BigInteger(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.CheckConstraint("quantity > 0", name=op.f("ck_estimate_lines_quantity_positive")),
        sa.CheckConstraint(
            "total_tyiyn = quantity * unit_price_tyiyn",
            name=op.f("ck_estimate_lines_total_consistent"),
        ),
        sa.CheckConstraint(
            "unit_price_tyiyn >= 0", name=op.f("ck_estimate_lines_price_non_negative")
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "estimate_id"],
            ["estimates.organization_id", "estimates.id"],
            name="fk_estimate_lines_estimate_id_org",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "inventory_item_id"],
            ["inventory_items.organization_id", "inventory_items.id"],
            name="fk_estimate_lines_inventory_item_id_org",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_estimate_lines_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_estimate_lines")),
        sa.UniqueConstraint("organization_id", "id", name="uq_estimate_lines_org_id"),
    )
    op.create_index(
        op.f("ix_estimate_lines_estimate_id"), "estimate_lines", ["estimate_id"], unique=False
    )
    op.create_index(
        op.f("ix_estimate_lines_organization_id"),
        "estimate_lines",
        ["organization_id"],
        unique=False,
    )
    op.create_table(
        "evidence_files",
        sa.Column("service_request_id", sa.UUID(), nullable=False),
        sa.Column("note_id", sa.UUID(), nullable=True),
        sa.Column("uploaded_by_id", sa.UUID(), nullable=False),
        sa.Column(
            "kind",
            sa.Enum(
                "REQUEST_IMAGE",
                "COMPLETION_PHOTO",
                "NOTE_ATTACHMENT",
                name="file_kind",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("original_name", sa.String(length=255), nullable=False),
        sa.Column("storage_key", sa.String(length=255), nullable=False),
        sa.Column("content_type", sa.String(length=64), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("client_command_id", sa.UUID(), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.CheckConstraint(
            "size_bytes <= 10485760", name=op.f("ck_evidence_files_size_limit_10mib")
        ),
        sa.CheckConstraint("size_bytes > 0", name=op.f("ck_evidence_files_size_positive")),
        sa.ForeignKeyConstraint(
            ["organization_id", "note_id"],
            ["work_notes.organization_id", "work_notes.id"],
            name="fk_evidence_files_note_id_org",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "service_request_id"],
            ["service_requests.organization_id", "service_requests.id"],
            name="fk_evidence_files_service_request_id_org",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_evidence_files_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by_id"],
            ["users.id"],
            name=op.f("fk_evidence_files_uploaded_by_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_evidence_files")),
        sa.UniqueConstraint("organization_id", "client_command_id", name="uq_evidence_command"),
        sa.UniqueConstraint("organization_id", "id", name="uq_evidence_files_org_id"),
        sa.UniqueConstraint("storage_key", name=op.f("uq_evidence_files_storage_key")),
    )
    op.create_index(
        op.f("ix_evidence_files_organization_id"),
        "evidence_files",
        ["organization_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_evidence_files_service_request_id"),
        "evidence_files",
        ["service_request_id"],
        unique=False,
    )
    # audit_events is append-only (ORG-05): reject UPDATE and DELETE at the database level.
    op.execute(
        """
        CREATE FUNCTION audit_events_immutable() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'audit_events is append-only' USING ERRCODE = 'integrity_constraint_violation';
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        "CREATE TRIGGER trg_audit_events_immutable BEFORE UPDATE OR DELETE ON audit_events "
        "FOR EACH ROW EXECUTE FUNCTION audit_events_immutable()"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_audit_events_immutable ON audit_events")
    op.execute("DROP FUNCTION IF EXISTS audit_events_immutable()")
    op.drop_index(op.f("ix_evidence_files_service_request_id"), table_name="evidence_files")
    op.drop_index(op.f("ix_evidence_files_organization_id"), table_name="evidence_files")
    op.drop_table("evidence_files")
    op.drop_index(op.f("ix_estimate_lines_organization_id"), table_name="estimate_lines")
    op.drop_index(op.f("ix_estimate_lines_estimate_id"), table_name="estimate_lines")
    op.drop_table("estimate_lines")
    op.drop_index("ix_work_notes_request_created", table_name="work_notes")
    op.drop_index(op.f("ix_work_notes_organization_id"), table_name="work_notes")
    op.drop_table("work_notes")
    op.drop_index(
        "uq_sla_events_one_escalation",
        table_name="sla_events",
        postgresql_where=sa.text("kind = 'ESCALATED'"),
    )
    op.drop_index("ix_sla_events_request_time", table_name="sla_events")
    op.drop_index(op.f("ix_sla_events_organization_id"), table_name="sla_events")
    op.drop_table("sla_events")
    op.drop_index("ix_status_history_request_created", table_name="request_status_history")
    op.drop_index(
        op.f("ix_request_status_history_organization_id"), table_name="request_status_history"
    )
    op.drop_table("request_status_history")
    op.drop_index("ix_notifications_recipient_read", table_name="notifications")
    op.drop_index(op.f("ix_notifications_organization_id"), table_name="notifications")
    op.drop_table("notifications")
    op.drop_index(op.f("ix_material_usages_service_request_id"), table_name="material_usages")
    op.drop_index(op.f("ix_material_usages_organization_id"), table_name="material_usages")
    op.drop_table("material_usages")
    op.drop_index(op.f("ix_feedback_organization_id"), table_name="feedback")
    op.drop_table("feedback")
    op.drop_index(
        "uq_estimates_one_open_per_request",
        table_name="estimates",
        postgresql_where=sa.text("status IN ('DRAFT','AWAITING_APPROVAL')"),
    )
    op.drop_index(op.f("ix_estimates_service_request_id"), table_name="estimates")
    op.drop_index(op.f("ix_estimates_organization_id"), table_name="estimates")
    op.drop_table("estimates")
    op.drop_index(
        "uq_assignments_one_active_per_request",
        table_name="assignments",
        postgresql_where=sa.text("status IN ('SCHEDULED','ACCEPTED','IN_PROGRESS','BLOCKED')"),
    )
    op.drop_index(op.f("ix_assignments_technician_profile_id"), table_name="assignments")
    op.drop_index(op.f("ix_assignments_service_request_id"), table_name="assignments")
    op.drop_index(op.f("ix_assignments_organization_id"), table_name="assignments")
    op.drop_index("ix_assignments_org_start", table_name="assignments")
    op.drop_table("assignments")
    op.drop_index(
        op.f("ix_asset_service_history_organization_id"), table_name="asset_service_history"
    )
    op.drop_index(op.f("ix_asset_service_history_asset_id"), table_name="asset_service_history")
    op.drop_table("asset_service_history")
    op.drop_index(op.f("ix_service_requests_property_id"), table_name="service_requests")
    op.drop_index(op.f("ix_service_requests_organization_id"), table_name="service_requests")
    op.drop_index(op.f("ix_service_requests_customer_id"), table_name="service_requests")
    op.drop_index(op.f("ix_service_requests_asset_id"), table_name="service_requests")
    op.drop_index("ix_requests_org_status", table_name="service_requests")
    op.drop_index("ix_requests_org_sla_due", table_name="service_requests")
    op.drop_index("ix_requests_org_created", table_name="service_requests")
    op.drop_table("service_requests")
    op.drop_index(
        op.f("ix_technician_time_off_technician_profile_id"), table_name="technician_time_off"
    )
    op.drop_index(op.f("ix_technician_time_off_organization_id"), table_name="technician_time_off")
    op.drop_table("technician_time_off")
    op.drop_index(op.f("ix_technician_skills_organization_id"), table_name="technician_skills")
    op.drop_table("technician_skills")
    op.drop_index(
        op.f("ix_technician_availability_technician_profile_id"),
        table_name="technician_availability",
    )
    op.drop_index(
        op.f("ix_technician_availability_organization_id"), table_name="technician_availability"
    )
    op.drop_table("technician_availability")
    op.drop_index(op.f("ix_maintenance_plans_organization_id"), table_name="maintenance_plans")
    op.drop_index(op.f("ix_maintenance_plans_asset_id"), table_name="maintenance_plans")
    op.drop_table("maintenance_plans")
    op.drop_index(op.f("ix_technician_profiles_organization_id"), table_name="technician_profiles")
    op.drop_table("technician_profiles")
    op.drop_index(op.f("ix_property_customers_user_id"), table_name="property_customers")
    op.drop_index(op.f("ix_property_customers_organization_id"), table_name="property_customers")
    op.drop_table("property_customers")
    op.drop_index(
        op.f("ix_inventory_adjustments_organization_id"), table_name="inventory_adjustments"
    )
    op.drop_index(
        op.f("ix_inventory_adjustments_inventory_item_id"), table_name="inventory_adjustments"
    )
    op.drop_table("inventory_adjustments")
    op.drop_index(
        op.f("ix_category_required_skills_organization_id"), table_name="category_required_skills"
    )
    op.drop_table("category_required_skills")
    op.drop_index(op.f("ix_assets_property_id"), table_name="assets")
    op.drop_index(op.f("ix_assets_organization_id"), table_name="assets")
    op.drop_table("assets")
    op.drop_index(op.f("ix_skills_organization_id"), table_name="skills")
    op.drop_table("skills")
    op.drop_index(op.f("ix_service_categories_organization_id"), table_name="service_categories")
    op.drop_table("service_categories")
    op.drop_index(op.f("ix_properties_organization_id"), table_name="properties")
    op.drop_table("properties")
    op.drop_index(
        op.f("ix_organization_working_hours_organization_id"),
        table_name="organization_working_hours",
    )
    op.drop_table("organization_working_hours")
    op.drop_index(
        op.f("ix_organization_memberships_user_id"), table_name="organization_memberships"
    )
    op.drop_index(
        op.f("ix_organization_memberships_organization_id"), table_name="organization_memberships"
    )
    op.drop_table("organization_memberships")
    op.drop_index(
        op.f("ix_organization_holidays_organization_id"), table_name="organization_holidays"
    )
    op.drop_table("organization_holidays")
    op.drop_index(op.f("ix_inventory_items_organization_id"), table_name="inventory_items")
    op.drop_table("inventory_items")
    op.drop_index(op.f("ix_idempotency_keys_organization_id"), table_name="idempotency_keys")
    op.drop_table("idempotency_keys")
    op.drop_index("ix_auth_sessions_user_active", table_name="auth_sessions")
    op.drop_index(op.f("ix_auth_sessions_previous_refresh_token_hash"), table_name="auth_sessions")
    op.drop_table("auth_sessions")
    op.drop_index("uq_users_email_lower", table_name="users")
    op.drop_table("users")
    op.drop_table("organizations")
    op.drop_index("ix_login_attempts_ip_created", table_name="login_attempts")
    op.drop_index("ix_login_attempts_email_created", table_name="login_attempts")
    op.drop_table("login_attempts")
    op.drop_index("ix_audit_org_created", table_name="audit_events")
    op.drop_index(op.f("ix_audit_events_organization_id"), table_name="audit_events")
    op.drop_index(op.f("ix_audit_events_actor_id"), table_name="audit_events")
    op.drop_table("audit_events")
