from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("public_id", name="uq_users_public_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), default=uuid4)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(512))
    disabled: Mapped[bool] = mapped_column(Boolean, default=False)
    memberships: Mapped[list[Membership]] = relationship(back_populates="user")


class Location(Base):
    __tablename__ = "locations"
    __table_args__ = (
        UniqueConstraint("public_id", name="uq_locations_public_id"),
        CheckConstraint("revision >= 1", name="ck_locations_revision_positive"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), default=uuid4)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class Membership(Base):
    __tablename__ = "memberships"
    __table_args__ = (
        UniqueConstraint("user_id", "location_id"),
        CheckConstraint("role IN ('operator', 'viewer')"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    location_id: Mapped[int] = mapped_column(
        ForeignKey("locations.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[str] = mapped_column(String(16))
    user: Mapped[User] = relationship(back_populates="memberships")
    location: Mapped[Location] = relationship()


class AuthSession(Base):
    __tablename__ = "auth_sessions"
    __table_args__ = (CheckConstraint("last_seen_at <= absolute_expires_at"),)

    token_digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    absolute_expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), index=True
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DataSource(Base):
    __tablename__ = "data_sources"
    __table_args__ = (
        UniqueConstraint("id", "location_id"),
        CheckConstraint("kind IN ('observed', 'synthetic', 'derived')"),
        CheckConstraint(
            "(kind = 'synthetic' AND generator_run_id IS NOT NULL) OR "
            "(kind IN ('observed', 'derived') AND origin IS NOT NULL "
            "AND version IS NOT NULL AND content_hash IS NOT NULL)"
        ),
        Index(
            "ix_data_sources_location_id_id",
            "location_id",
            "id",
        ),
        Index(
            "uq_data_sources_synthetic_run",
            "location_id",
            "kind",
            "generator_run_id",
            unique=True,
            postgresql_where=text("kind = 'synthetic'"),
        ),
        Index(
            "uq_data_sources_observed_hash",
            "location_id",
            "kind",
            "origin",
            "version",
            "content_hash",
            unique=True,
            postgresql_where=text("kind IN ('observed', 'derived')"),
        ),
        ForeignKeyConstraint(["location_id"], ["locations.id"], ondelete="CASCADE"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    location_id: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    origin: Mapped[str | None] = mapped_column(String(500))
    version: Mapped[str | None] = mapped_column(String(100))
    license_status: Mapped[str] = mapped_column(String(100), nullable=False)
    acquired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    content_hash: Mapped[str | None] = mapped_column(String(64))
    generator_run_id: Mapped[str | None] = mapped_column(String(200))
    transformation_version: Mapped[str | None] = mapped_column(String(100))


class SourceParent(Base):
    __tablename__ = "source_parents"
    __table_args__ = (
        CheckConstraint("source_id <> parent_source_id"),
        ForeignKeyConstraint(
            ["source_id", "location_id"],
            ["data_sources.id", "data_sources.location_id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["parent_source_id", "location_id"],
            ["data_sources.id", "data_sources.location_id"],
            ondelete="RESTRICT",
        ),
    )

    source_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    parent_source_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    location_id: Mapped[int] = mapped_column(Integer, primary_key=True)


class Item(Base):
    __tablename__ = "items"
    __table_args__ = (
        UniqueConstraint("id", "location_id"),
        CheckConstraint("unit IN ('kg', 'L', 'count')"),
        CheckConstraint("kg_per_unit IS NULL OR kg_per_unit > 0"),
        ForeignKeyConstraint(
            ["source_id", "location_id"],
            ["data_sources.id", "data_sources.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(["location_id"], ["locations.id"], ondelete="CASCADE"),
        Index("ix_items_location_id_id", "location_id", "id"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    location_id: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    unit: Mapped[str] = mapped_column(String(16), nullable=False)
    source_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    kg_per_unit: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))


class Supplier(Base):
    __tablename__ = "suppliers"
    __table_args__ = (
        UniqueConstraint("id", "location_id"),
        UniqueConstraint("location_id", "code"),
        CheckConstraint("length(trim(code)) > 0"),
        CheckConstraint("length(trim(name)) > 0"),
        ForeignKeyConstraint(["location_id"], ["locations.id"], ondelete="CASCADE"),
        Index("ix_suppliers_location_id_id", "location_id", "id"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    location_id: Mapped[int] = mapped_column(Integer, nullable=False)
    code: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SupplierTerm(Base):
    __tablename__ = "supplier_terms"
    __table_args__ = (
        UniqueConstraint("id", "location_id"),
        CheckConstraint("lead_days >= 0"),
        CheckConstraint("pack_qty > 0"),
        CheckConstraint("min_order_qty >= 0"),
        CheckConstraint("shelf_life_days > 0"),
        CheckConstraint("unit_cost >= 0"),
        CheckConstraint("version >= 1"),
        ForeignKeyConstraint(
            ["item_id", "location_id"],
            ["items.id", "items.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["supplier_id", "location_id"],
            ["suppliers.id", "suppliers.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["source_id", "location_id"],
            ["data_sources.id", "data_sources.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(["location_id"], ["locations.id"], ondelete="CASCADE"),
        Index(
            "uq_supplier_terms_active_item_location",
            "location_id",
            "item_id",
            unique=True,
            postgresql_where=text("active"),
        ),
        Index("ix_supplier_terms_location_item_id", "location_id", "item_id", "id"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    location_id: Mapped[int] = mapped_column(Integer, nullable=False)
    item_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    supplier_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    lead_days: Mapped[int] = mapped_column(Integer, nullable=False)
    pack_qty: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    min_order_qty: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    shelf_life_days: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_cost: Mapped[int] = mapped_column(BigInteger, nullable=False)
    source_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class ItemExternalIdentity(Base):
    __tablename__ = "item_external_identities"
    __table_args__ = (
        ForeignKeyConstraint(
            ["source_id", "location_id"],
            ["data_sources.id", "data_sources.location_id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["item_id", "location_id"],
            ["items.id", "items.location_id"],
            ondelete="CASCADE",
        ),
    )

    location_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    external_id: Mapped[str] = mapped_column(String(200), primary_key=True)
    item_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)


class SupplierExternalIdentity(Base):
    __tablename__ = "supplier_external_identities"
    __table_args__ = (
        ForeignKeyConstraint(
            ["source_id", "location_id"],
            ["data_sources.id", "data_sources.location_id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["supplier_id", "location_id"],
            ["suppliers.id", "suppliers.location_id"],
            ondelete="CASCADE",
        ),
    )

    location_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    external_id: Mapped[str] = mapped_column(String(200), primary_key=True)
    supplier_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)


class DemandImport(Base):
    __tablename__ = "demand_imports"
    __table_args__ = (
        UniqueConstraint("id", "location_id"),
        UniqueConstraint(
            "location_id",
            "source_id",
            "content_hash",
            name="uq_demand_imports_location_id_source_id_content_hash",
        ),
        ForeignKeyConstraint(
            ["source_id", "location_id"],
            ["data_sources.id", "data_sources.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(["location_id"], ["locations.id"], ondelete="CASCADE"),
        ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="RESTRICT"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    location_id: Mapped[int] = mapped_column(Integer, nullable=False)
    source_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    actor_id: Mapped[int] = mapped_column(Integer, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class DemandObservation(Base):
    __tablename__ = "demand_observations"
    __table_args__ = (
        UniqueConstraint("id", "location_id"),
        UniqueConstraint(
            "location_id",
            "item_id",
            "period",
            "granularity",
            name="uq_demand_series_period",
        ),
        UniqueConstraint(
            "location_id",
            "source_id",
            "source_record_id",
            name="uq_demand_source_record",
        ),
        CheckConstraint("quantity >= 0", name="ck_demand_quantity_nonnegative"),
        CheckConstraint(
            "granularity IN ('day', 'week', 'month')", name="ck_demand_granularity"
        ),
        CheckConstraint(
            "target_kind IN ('sales', 'orders', 'consumption', 'simulated_demand')",
            name="ck_demand_target_kind",
        ),
        ForeignKeyConstraint(
            ["item_id", "location_id"],
            ["items.id", "items.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["source_id", "location_id"],
            ["data_sources.id", "data_sources.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(["location_id"], ["locations.id"], ondelete="CASCADE"),
        ForeignKeyConstraint(
            ["import_id", "location_id"],
            ["demand_imports.id", "demand_imports.location_id"],
            ondelete="RESTRICT",
        ),
        Index("ix_demand_observations_location_period", "location_id", "period"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    location_id: Mapped[int] = mapped_column(Integer, nullable=False)
    item_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    period: Mapped[date] = mapped_column(Date, nullable=False)
    granularity: Mapped[str] = mapped_column(String(16), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    unit: Mapped[str] = mapped_column(String(16), nullable=False)
    target_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    availability_flag: Mapped[bool | None] = mapped_column(Boolean)
    source_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    source_record_id: Mapped[str] = mapped_column(String(200), nullable=False)
    import_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)


class InventoryBatch(Base):
    __tablename__ = "inventory_batches"
    __table_args__ = (
        UniqueConstraint("id", "location_id"),
        CheckConstraint("eligibility IN ('eligible', 'blocked', 'unknown')"),
        CheckConstraint("expiry_on IS NULL OR received_on < expiry_on"),
        ForeignKeyConstraint(
            ["item_id", "location_id"],
            ["items.id", "items.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["source_id", "location_id"],
            ["data_sources.id", "data_sources.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(["location_id"], ["locations.id"], ondelete="CASCADE"),
        Index(
            "ix_inventory_batches_location_item_expiry",
            "location_id",
            "item_id",
            "expiry_on",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    location_id: Mapped[int] = mapped_column(Integer, nullable=False)
    item_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    received_on: Mapped[date] = mapped_column(Date, nullable=False)
    expiry_on: Mapped[date | None] = mapped_column(Date)
    eligibility: Mapped[str] = mapped_column(String(16), nullable=False)
    source_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)


class BatchExternalIdentity(Base):
    __tablename__ = "batch_external_identities"
    __table_args__ = (
        ForeignKeyConstraint(
            ["source_id", "location_id"],
            ["data_sources.id", "data_sources.location_id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["batch_id", "location_id"],
            ["inventory_batches.id", "inventory_batches.location_id"],
            ondelete="CASCADE",
        ),
    )

    location_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    external_id: Mapped[str] = mapped_column(String(200), primary_key=True)
    batch_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)


class InventoryMovement(Base):
    __tablename__ = "inventory_movements"
    __table_args__ = (
        UniqueConstraint("id", "location_id"),
        UniqueConstraint(
            "id",
            "location_id",
            "batch_id",
            name="uq_inventory_movements_id_location_batch",
        ),
        UniqueConstraint("location_id", "event_id", name="uq_inventory_movement_event"),
        CheckConstraint("quantity > 0", name="ck_inventory_movement_quantity_positive"),
        CheckConstraint(
            "kind IN ('receipt', 'consumption', 'discard', 'adjustment_in', 'adjustment_out')",
            name="ck_inventory_movement_kind",
        ),
        ForeignKeyConstraint(
            ["batch_id", "location_id"],
            ["inventory_batches.id", "inventory_batches.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["source_id", "location_id"],
            ["data_sources.id", "data_sources.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(["location_id"], ["locations.id"], ondelete="CASCADE"),
        Index(
            "ix_inventory_movements_location_batch_occurred",
            "location_id",
            "batch_id",
            "occurred_at",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    location_id: Mapped[int] = mapped_column(Integer, nullable=False)
    event_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    batch_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    kind: Mapped[str] = mapped_column(String(24), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    source_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)


class WasteRecord(Base):
    __tablename__ = "waste_records"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_waste_quantity_positive"),
        CheckConstraint("length(trim(reason)) > 0", name="ck_waste_reason_nonempty"),
        CheckConstraint(
            "measurement_kind IN ('measured', 'estimated', 'simulated')",
            name="ck_waste_measurement_kind",
        ),
        UniqueConstraint("movement_id", name="uq_waste_movement"),
        ForeignKeyConstraint(
            ["batch_id", "location_id"],
            ["inventory_batches.id", "inventory_batches.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["movement_id", "location_id", "batch_id"],
            [
                "inventory_movements.id",
                "inventory_movements.location_id",
                "inventory_movements.batch_id",
            ],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["source_id", "location_id"],
            ["data_sources.id", "data_sources.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(["location_id"], ["locations.id"], ondelete="CASCADE"),
    )

    event_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    location_id: Mapped[int] = mapped_column(Integer, nullable=False)
    batch_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    movement_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    unit: Mapped[str] = mapped_column(String(16), nullable=False)
    reason: Mapped[str] = mapped_column(String(200), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    measurement_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    source_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)


class Inbound(Base):
    __tablename__ = "inbound"
    __table_args__ = (
        UniqueConstraint("id", "location_id"),
        UniqueConstraint(
            "location_id", "received_batch_id", name="uq_inbound_received_batch"
        ),
        CheckConstraint("quantity > 0", name="ck_inbound_quantity_positive"),
        CheckConstraint(
            "status IN ('pending', 'confirmed', 'received')", name="ck_inbound_status"
        ),
        CheckConstraint("version >= 1", name="ck_inbound_version_positive"),
        CheckConstraint(
            "(status = 'received') = (received_batch_id IS NOT NULL)",
            name="ck_inbound_received_batch_state",
        ),
        CheckConstraint(
            "expiry_on IS NULL OR arrival_on < expiry_on",
            name="ck_inbound_expiry_after_arrival",
        ),
        ForeignKeyConstraint(
            ["item_id", "location_id"],
            ["items.id", "items.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["supplier_id", "location_id"],
            ["suppliers.id", "suppliers.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["source_id", "location_id"],
            ["data_sources.id", "data_sources.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["received_batch_id", "location_id"],
            ["inventory_batches.id", "inventory_batches.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(["location_id"], ["locations.id"], ondelete="CASCADE"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    location_id: Mapped[int] = mapped_column(Integer, nullable=False)
    item_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    supplier_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    arrival_on: Mapped[date] = mapped_column(Date, nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    unit: Mapped[str] = mapped_column(String(16), nullable=False)
    expiry_on: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    source_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    received_batch_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AnalysisSnapshot(Base):
    __tablename__ = "analysis_snapshots"
    __table_args__ = (
        UniqueConstraint("id", "location_id"),
        CheckConstraint("revision >= 1"),
        ForeignKeyConstraint(["location_id"], ["locations.id"], ondelete="RESTRICT"),
        Index("ix_analysis_snapshots_location_created", "location_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    location_id: Mapped[int] = mapped_column(Integer, nullable=False)
    as_of: Mapped[date] = mapped_column(Date, nullable=False)
    demand_cutoff: Mapped[date] = mapped_column(Date, nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SnapshotItem(Base):
    __tablename__ = "snapshot_items"
    __table_args__ = (
        ForeignKeyConstraint(
            ["snapshot_id", "location_id"],
            ["analysis_snapshots.id", "analysis_snapshots.location_id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["item_id", "location_id"],
            ["items.id", "items.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["source_id", "location_id"],
            ["data_sources.id", "data_sources.location_id"],
            ondelete="RESTRICT",
        ),
    )

    snapshot_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    location_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    item_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    unit: Mapped[str] = mapped_column(String(16), nullable=False)
    source_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)


class SnapshotBatch(Base):
    __tablename__ = "snapshot_batches"
    __table_args__ = (
        ForeignKeyConstraint(
            ["snapshot_id", "location_id"],
            ["analysis_snapshots.id", "analysis_snapshots.location_id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["batch_id", "location_id"],
            ["inventory_batches.id", "inventory_batches.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["item_id", "location_id"],
            ["items.id", "items.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["source_id", "location_id"],
            ["data_sources.id", "data_sources.location_id"],
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "physical_qty >= 0 AND usable_qty >= 0 AND usable_qty <= physical_qty"
        ),
        Index(
            "ix_snapshot_batches_snapshot_item_expiry",
            "snapshot_id",
            "item_id",
            "expiry_on",
        ),
    )

    snapshot_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    location_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    batch_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    item_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    received_on: Mapped[date] = mapped_column(Date, nullable=False)
    expiry_on: Mapped[date | None] = mapped_column(Date)
    eligibility: Mapped[str] = mapped_column(String(16), nullable=False)
    physical_qty: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    usable_qty: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    unit: Mapped[str] = mapped_column(String(16), nullable=False)
    source_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)


class SnapshotInbound(Base):
    __tablename__ = "snapshot_inbound"
    __table_args__ = (
        ForeignKeyConstraint(
            ["snapshot_id", "location_id"],
            ["analysis_snapshots.id", "analysis_snapshots.location_id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["inbound_id", "location_id"],
            ["inbound.id", "inbound.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["item_id", "location_id"],
            ["items.id", "items.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["supplier_id", "location_id"],
            ["suppliers.id", "suppliers.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["source_id", "location_id"],
            ["data_sources.id", "data_sources.location_id"],
            ondelete="RESTRICT",
        ),
        CheckConstraint("quantity > 0"),
        Index("ix_snapshot_inbound_snapshot_arrival", "snapshot_id", "arrival_on"),
    )

    snapshot_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    location_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    inbound_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    item_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    supplier_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    arrival_on: Mapped[date] = mapped_column(Date, nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    unit: Mapped[str] = mapped_column(String(16), nullable=False)
    expiry_on: Mapped[date | None] = mapped_column(Date)
    source_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)


class SnapshotDemand(Base):
    __tablename__ = "snapshot_demand"
    __table_args__ = (
        ForeignKeyConstraint(
            ["snapshot_id", "location_id"],
            ["analysis_snapshots.id", "analysis_snapshots.location_id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["observation_id", "location_id"],
            ["demand_observations.id", "demand_observations.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["item_id", "location_id"],
            ["items.id", "items.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["source_id", "location_id"],
            ["data_sources.id", "data_sources.location_id"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "snapshot_id", "location_id", "item_id", "period", "granularity"
        ),
        CheckConstraint("quantity >= 0"),
        Index(
            "ix_snapshot_demand_snapshot_item_period",
            "snapshot_id",
            "item_id",
            "period",
        ),
    )

    snapshot_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    location_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    observation_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    item_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    period: Mapped[date] = mapped_column(Date, nullable=False)
    granularity: Mapped[str] = mapped_column(String(16), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    unit: Mapped[str] = mapped_column(String(16), nullable=False)
    target_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    availability_flag: Mapped[bool | None] = mapped_column(Boolean)
    source_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    source_record_id: Mapped[str] = mapped_column(String(200), nullable=False)


class SnapshotSupplierTerm(Base):
    __tablename__ = "snapshot_supplier_terms"
    __table_args__ = (
        ForeignKeyConstraint(
            ["snapshot_id", "location_id"],
            ["analysis_snapshots.id", "analysis_snapshots.location_id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["term_id", "location_id"],
            ["supplier_terms.id", "supplier_terms.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["supplier_id", "location_id"],
            ["suppliers.id", "suppliers.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["item_id", "location_id"],
            ["items.id", "items.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["supplier_id", "location_id"],
            ["suppliers.id", "suppliers.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["source_id", "location_id"],
            ["data_sources.id", "data_sources.location_id"],
            ondelete="RESTRICT",
        ),
    )

    snapshot_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    location_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    term_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    item_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    supplier_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    lead_days: Mapped[int] = mapped_column(Integer, nullable=False)
    pack_qty: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    min_order_qty: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    shelf_life_days: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_cost: Mapped[int] = mapped_column(BigInteger, nullable=False)
    source_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)


class ForecastRun(Base):
    __tablename__ = "forecast_runs"
    __table_args__ = (
        UniqueConstraint("id", "location_id"),
        CheckConstraint("horizon_days BETWEEN 1 AND 30"),
        CheckConstraint("status IN ('available', 'partial', 'unavailable')"),
        ForeignKeyConstraint(
            ["snapshot_id", "location_id"],
            ["analysis_snapshots.id", "analysis_snapshots.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(["location_id"], ["locations.id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="RESTRICT"),
        Index("ix_forecast_runs_location_created", "location_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    location_id: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    actor_id: Mapped[int] = mapped_column(Integer, nullable=False)
    cutoff: Mapped[date] = mapped_column(Date, nullable=False)
    horizon_days: Mapped[int] = mapped_column(Integer, nullable=False)
    model: Mapped[str] = mapped_column(String(64), nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    provisional: Mapped[bool] = mapped_column(Boolean, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    limitations: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    item_results: Mapped[list[dict[str, str | None]]] = mapped_column(
        JSON, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ForecastPointRecord(Base):
    __tablename__ = "forecast_points"
    __table_args__ = (
        ForeignKeyConstraint(
            ["forecast_id", "location_id"],
            ["forecast_runs.id", "forecast_runs.location_id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["item_id", "location_id"],
            ["items.id", "items.location_id"],
            ondelete="RESTRICT",
        ),
        CheckConstraint("quantity >= 0"),
        Index("ix_forecast_points_run_item_period", "forecast_id", "item_id", "period"),
    )

    forecast_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    location_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    item_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    period: Mapped[date] = mapped_column(Date, primary_key=True)
    quantity: Mapped[Decimal] = mapped_column(Numeric(38, 18), nullable=False)
    unit: Mapped[str] = mapped_column(String(16), nullable=False)
    target_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    granularity: Mapped[str] = mapped_column(String(16), nullable=False)


class ForecastRunSource(Base):
    __tablename__ = "forecast_run_sources"
    __table_args__ = (
        ForeignKeyConstraint(
            ["forecast_id", "location_id"],
            ["forecast_runs.id", "forecast_runs.location_id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["source_id", "location_id"],
            ["data_sources.id", "data_sources.location_id"],
            ondelete="RESTRICT",
        ),
    )

    forecast_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    location_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)


class RiskReport(Base):
    __tablename__ = "risk_reports"
    __table_args__ = (
        UniqueConstraint("id", "location_id"),
        CheckConstraint("horizon_days BETWEEN 1 AND 30"),
        CheckConstraint("status IN ('available', 'partial', 'unavailable')"),
        ForeignKeyConstraint(
            ["snapshot_id", "location_id"],
            ["analysis_snapshots.id", "analysis_snapshots.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(["location_id"], ["locations.id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="RESTRICT"),
        Index("ix_risk_reports_location_created", "location_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    location_id: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    actor_id: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    cutoff: Mapped[date] = mapped_column(Date, nullable=False)
    horizon_days: Mapped[int] = mapped_column(Integer, nullable=False)
    algorithm_version: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    limitations: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class RiskReportForecast(Base):
    __tablename__ = "risk_report_forecasts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["risk_report_id", "location_id"],
            ["risk_reports.id", "risk_reports.location_id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["forecast_id", "location_id"],
            ["forecast_runs.id", "forecast_runs.location_id"],
            ondelete="RESTRICT",
        ),
    )

    risk_report_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    location_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    forecast_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    model: Mapped[str] = mapped_column(String(64), nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    provisional: Mapped[bool] = mapped_column(Boolean, nullable=False)
    forecast_status: Mapped[str] = mapped_column(String(16), nullable=False)
    source_ids: Mapped[list[str]] = mapped_column(JSON, nullable=False)


class RiskItemResult(Base):
    __tablename__ = "risk_item_results"
    __table_args__ = (
        ForeignKeyConstraint(
            ["risk_report_id", "location_id"],
            ["risk_reports.id", "risk_reports.location_id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["item_id", "location_id"],
            ["items.id", "items.location_id"],
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "status IN ('at_risk', 'not_projected_at_risk', 'outside_horizon', 'unknown')"
        ),
        CheckConstraint(
            "demand_qty IS NULL OR (demand_qty >= 0 AND fulfilled_qty >= 0 AND unmet_qty >= 0)"
        ),
        Index("ix_risk_item_results_report_item", "risk_report_id", "item_id"),
    )

    risk_report_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    location_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    item_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    unit: Mapped[str] = mapped_column(String(16), nullable=False)
    target_kind: Mapped[str | None] = mapped_column(String(32))
    granularity: Mapped[str | None] = mapped_column(String(16))
    demand_qty: Mapped[Decimal | None] = mapped_column(Numeric(38, 18))
    fulfilled_qty: Mapped[Decimal | None] = mapped_column(Numeric(38, 18))
    unmet_qty: Mapped[Decimal | None] = mapped_column(Numeric(38, 18))
    starting_physical_qty: Mapped[Decimal] = mapped_column(
        Numeric(38, 18), nullable=False
    )
    starting_usable_qty: Mapped[Decimal] = mapped_column(
        Numeric(38, 18), nullable=False
    )
    projected_inbound_qty: Mapped[Decimal | None] = mapped_column(Numeric(38, 18))
    projected_expired_qty: Mapped[Decimal | None] = mapped_column(Numeric(38, 18))
    ending_physical_qty: Mapped[Decimal | None] = mapped_column(Numeric(38, 18))
    ending_usable_qty: Mapped[Decimal | None] = mapped_column(Numeric(38, 18))
    limitations: Mapped[list[str]] = mapped_column(JSON, nullable=False)


class RiskDayResult(Base):
    __tablename__ = "risk_day_results"
    __table_args__ = (
        ForeignKeyConstraint(
            ["risk_report_id", "location_id", "item_id"],
            [
                "risk_item_results.risk_report_id",
                "risk_item_results.location_id",
                "risk_item_results.item_id",
            ],
            ondelete="CASCADE",
        ),
        CheckConstraint("demand_qty >= 0 AND fulfilled_qty >= 0 AND unmet_qty >= 0"),
    )

    risk_report_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    location_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    item_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    period: Mapped[date] = mapped_column(Date, primary_key=True)
    demand_qty: Mapped[Decimal] = mapped_column(Numeric(38, 18), nullable=False)
    fulfilled_qty: Mapped[Decimal] = mapped_column(Numeric(38, 18), nullable=False)
    unmet_qty: Mapped[Decimal] = mapped_column(Numeric(38, 18), nullable=False)


class RiskBatchResult(Base):
    __tablename__ = "risk_batch_results"
    __table_args__ = (
        ForeignKeyConstraint(
            ["risk_report_id", "location_id"],
            ["risk_reports.id", "risk_reports.location_id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["snapshot_id", "location_id", "batch_id"],
            [
                "snapshot_batches.snapshot_id",
                "snapshot_batches.location_id",
                "snapshot_batches.batch_id",
            ],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["snapshot_id", "location_id", "inbound_id"],
            [
                "snapshot_inbound.snapshot_id",
                "snapshot_inbound.location_id",
                "snapshot_inbound.inbound_id",
            ],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["item_id", "location_id"],
            ["items.id", "items.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["source_id", "location_id"],
            ["data_sources.id", "data_sources.location_id"],
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "(entity_kind = 'batch' AND batch_id IS NOT NULL AND inbound_id IS NULL) OR "
            "(entity_kind = 'inbound' AND inbound_id IS NOT NULL AND batch_id IS NULL)"
        ),
        CheckConstraint(
            "status IN ('at_risk', 'not_projected_at_risk', 'outside_horizon', 'unknown', 'already_expired', 'unavailable')"
        ),
        CheckConstraint(
            "starting_physical_qty >= 0 AND starting_usable_qty >= 0 AND "
            "(projected_received_qty IS NULL OR projected_received_qty >= 0) AND "
            "(fulfilled_qty IS NULL OR fulfilled_qty >= 0) AND "
            "(projected_expired_qty IS NULL OR projected_expired_qty >= 0) AND "
            "(ending_physical_qty IS NULL OR ending_physical_qty >= 0) AND "
            "(ending_usable_qty IS NULL OR ending_usable_qty >= 0)"
        ),
        Index("ix_risk_batch_results_report_item", "risk_report_id", "item_id"),
        Index(
            "uq_risk_batch_results_batch",
            "risk_report_id",
            "batch_id",
            unique=True,
            postgresql_where=text("batch_id IS NOT NULL"),
        ),
        Index(
            "uq_risk_batch_results_inbound",
            "risk_report_id",
            "inbound_id",
            unique=True,
            postgresql_where=text("inbound_id IS NOT NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    risk_report_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    location_id: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    item_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    entity_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    batch_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    inbound_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    source_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    received_on: Mapped[date | None] = mapped_column(Date)
    arrival_on: Mapped[date | None] = mapped_column(Date)
    expiry_on: Mapped[date | None] = mapped_column(Date)
    eligibility: Mapped[str] = mapped_column(String(16), nullable=False)
    unit: Mapped[str] = mapped_column(String(16), nullable=False)
    starting_physical_qty: Mapped[Decimal] = mapped_column(
        Numeric(38, 18), nullable=False
    )
    starting_usable_qty: Mapped[Decimal] = mapped_column(
        Numeric(38, 18), nullable=False
    )
    projected_received_qty: Mapped[Decimal | None] = mapped_column(Numeric(38, 18))
    fulfilled_qty: Mapped[Decimal | None] = mapped_column(Numeric(38, 18))
    projected_expired_qty: Mapped[Decimal | None] = mapped_column(Numeric(38, 18))
    ending_physical_qty: Mapped[Decimal | None] = mapped_column(Numeric(38, 18))
    ending_usable_qty: Mapped[Decimal | None] = mapped_column(Numeric(38, 18))
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    limitations: Mapped[list[str]] = mapped_column(JSON, nullable=False)


class ProcurementPlan(Base):
    __tablename__ = "procurement_plans"
    __table_args__ = (
        UniqueConstraint("id", "location_id"),
        ForeignKeyConstraint(
            ["snapshot_id", "location_id"],
            ["analysis_snapshots.id", "analysis_snapshots.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["risk_report_id", "location_id"],
            ["risk_reports.id", "risk_reports.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(["location_id"], ["locations.id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="RESTRICT"),
        CheckConstraint("budget_idr >= 0"),
        CheckConstraint(
            "remaining_budget_idr >= 0 AND remaining_budget_idr <= budget_idr"
        ),
        CheckConstraint("horizon_days BETWEEN 1 AND 30"),
        CheckConstraint(
            "status IN ('feasible', 'partial', 'unavailable', 'no_feasible_positive_order')"
        ),
        Index("ix_procurement_plans_location_created", "location_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    location_id: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    risk_report_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    actor_id: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    cutoff: Mapped[date] = mapped_column(Date, nullable=False)
    horizon_days: Mapped[int] = mapped_column(Integer, nullable=False)
    budget_idr: Mapped[int] = mapped_column(BigInteger, nullable=False)
    algorithm_version: Mapped[str] = mapped_column(String(64), nullable=False)
    item_priority: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    safety_stock_targets: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False)
    order_bounds: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False)
    remaining_budget_idr: Mapped[int] = mapped_column(BigInteger, nullable=False)
    forecast_evidence: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False
    )
    limitations: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ProcurementPlanForecast(Base):
    __tablename__ = "procurement_plan_forecasts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["plan_id", "location_id"],
            ["procurement_plans.id", "procurement_plans.location_id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["forecast_id", "location_id"],
            ["forecast_runs.id", "forecast_runs.location_id"],
            ondelete="RESTRICT",
        ),
    )
    plan_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    location_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    forecast_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    model: Mapped[str] = mapped_column(String(64), nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    provisional: Mapped[bool] = mapped_column(Boolean, nullable=False)
    forecast_status: Mapped[str] = mapped_column(String(16), nullable=False)
    source_ids: Mapped[list[str]] = mapped_column(JSON, nullable=False)


class ProcurementPlanLine(Base):
    __tablename__ = "procurement_plan_lines"
    __table_args__ = (
        ForeignKeyConstraint(
            ["plan_id", "location_id"],
            ["procurement_plans.id", "procurement_plans.location_id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["item_id", "location_id"],
            ["items.id", "items.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["term_id", "location_id"],
            ["supplier_terms.id", "supplier_terms.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["supplier_id", "location_id"],
            ["suppliers.id", "suppliers.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["supplier_source_id", "location_id"],
            ["data_sources.id", "data_sources.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["forecast_id", "location_id"],
            ["forecast_runs.id", "forecast_runs.location_id"],
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "quantity >= 0 AND projected_unmet_demand >= 0 AND projected_expiry_waste >= 0 AND ending_stock >= 0"
        ),
        CheckConstraint("cost_idr >= 0"),
        Index("ix_procurement_plan_lines_plan", "plan_id", "item_id"),
    )
    plan_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    location_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    item_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    term_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    supplier_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    supplier_source_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    unit: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    pack_qty: Mapped[Decimal | None] = mapped_column(Numeric(18, 3))
    min_order_qty: Mapped[Decimal | None] = mapped_column(Numeric(18, 3))
    max_order_qty: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    lead_days: Mapped[int | None] = mapped_column(Integer)
    arrival_on: Mapped[date | None] = mapped_column(Date)
    expiry_on: Mapped[date | None] = mapped_column(Date)
    unit_cost_idr: Mapped[int | None] = mapped_column(BigInteger)
    cost_idr: Mapped[int] = mapped_column(BigInteger, nullable=False)
    projected_unmet_demand: Mapped[Decimal | None] = mapped_column(Numeric(38, 18))
    projected_expiry_waste: Mapped[Decimal | None] = mapped_column(Numeric(38, 18))
    safety_stock_deficit: Mapped[Decimal | None] = mapped_column(Numeric(38, 18))
    ending_stock: Mapped[Decimal | None] = mapped_column(Numeric(38, 18))
    residual_shortage: Mapped[Decimal | None] = mapped_column(Numeric(38, 18))
    forecast_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    target_kind: Mapped[str | None] = mapped_column(String(32))
    model: Mapped[str | None] = mapped_column(String(64))
    model_version: Mapped[str | None] = mapped_column(String(64))
    provisional: Mapped[bool | None] = mapped_column(Boolean)
    limitations: Mapped[list[str]] = mapped_column(JSON, nullable=False)


class ProcurementProposal(Base):
    __tablename__ = "procurement_proposals"
    __table_args__ = (
        UniqueConstraint("id", "location_id"),
        UniqueConstraint("plan_id", "location_id"),
        ForeignKeyConstraint(
            ["plan_id", "location_id"],
            ["procurement_plans.id", "procurement_plans.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["snapshot_id", "location_id"],
            ["analysis_snapshots.id", "analysis_snapshots.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["risk_report_id", "location_id"],
            ["risk_reports.id", "risk_reports.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(["location_id"], ["locations.id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="RESTRICT"),
        CheckConstraint("version >= 1"),
        CheckConstraint("location_revision >= 1"),
        CheckConstraint("status IN ('pending', 'approved', 'rejected')"),
        Index("ix_procurement_proposals_location_created", "location_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    location_id: Mapped[int] = mapped_column(Integer, nullable=False)
    plan_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    snapshot_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    risk_report_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    created_by: Mapped[int] = mapped_column(Integer, nullable=False)
    location_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    evidence: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )


class ProposalDecision(Base):
    __tablename__ = "proposal_decisions"
    __table_args__ = (
        UniqueConstraint("proposal_id", "location_id"),
        UniqueConstraint("proposal_id", "proposal_version"),
        ForeignKeyConstraint(
            ["proposal_id", "location_id"],
            ["procurement_proposals.id", "procurement_proposals.location_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="RESTRICT"),
        CheckConstraint("proposal_version >= 1"),
        CheckConstraint("location_revision >= 1"),
        CheckConstraint("action IN ('approve', 'reject')"),
        Index("ix_proposal_decisions_location_decided", "location_id", "decided_at"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    proposal_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    location_id: Mapped[int] = mapped_column(Integer, nullable=False)
    proposal_version: Mapped[int] = mapped_column(Integer, nullable=False)
    resulting_version: Mapped[int] = mapped_column(Integer, nullable=False)
    action: Mapped[str] = mapped_column(String(16), nullable=False)
    actor_id: Mapped[int] = mapped_column(Integer, nullable=False)
    location_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str | None] = mapped_column(String(500))
    decided_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AgentRun(Base):
    __tablename__ = "agent_runs"
    __table_args__ = (
        UniqueConstraint("id", "location_id"),
        ForeignKeyConstraint(["location_id"], ["locations.id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="RESTRICT"),
        CheckConstraint(
            "status IN ('running', 'complete', 'partial', 'unavailable', 'failed')"
        ),
        Index("ix_agent_runs_location_created", "location_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    location_id: Mapped[int] = mapped_column(Integer, nullable=False)
    actor_id: Mapped[int] = mapped_column(Integer, nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    model: Mapped[str | None] = mapped_column(String(128))
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    tool_executions: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False)
    evidence_ids: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    result: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    failure_code: Mapped[str | None] = mapped_column(String(64))
    execution_limits: Mapped[dict[str, int]] = mapped_column(JSON, nullable=False)


class IdempotencyRecord(Base):
    __tablename__ = "idempotency_records"
    __table_args__ = (
        UniqueConstraint("actor_id", "location_id", "route", "key"),
        ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="CASCADE"),
        ForeignKeyConstraint(["location_id"], ["locations.id"], ondelete="CASCADE"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    actor_id: Mapped[int] = mapped_column(Integer, nullable=False)
    location_id: Mapped[int] = mapped_column(Integer, nullable=False)
    route: Mapped[str] = mapped_column(String(120), nullable=False)
    key: Mapped[str] = mapped_column(String(128), nullable=False)
    request_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    response_status: Mapped[int] = mapped_column(Integer, nullable=False)
    response_body: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
