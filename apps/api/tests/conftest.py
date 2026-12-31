from uuid import uuid4

import pytest
from database_guard import activate_isolated_test_database, require_engine_identity

_test_database_identity = activate_isolated_test_database()

from api import auth
from api.database import SessionLocal, engine
from api.models import (
    AgentRun,
    AnalysisSnapshot,
    AuthSession,
    BatchExternalIdentity,
    DataSource,
    DemandImport,
    DemandObservation,
    ForecastPointRecord,
    ForecastRun,
    ForecastRunSource,
    IdempotencyRecord,
    Inbound,
    InventoryBatch,
    InventoryMovement,
    Item,
    ItemExternalIdentity,
    Location,
    Membership,
    ProcurementPlan,
    ProcurementProposal,
    ProposalDecision,
    RiskReport,
    SnapshotBatch,
    SnapshotDemand,
    SnapshotInbound,
    SnapshotItem,
    SnapshotSupplierTerm,
    SourceParent,
    Supplier,
    SupplierExternalIdentity,
    SupplierTerm,
    User,
    WasteRecord,
)

PASSWORD = "valid-test-password-934!"

require_engine_identity(engine, _test_database_identity)


@pytest.fixture
def account():
    suffix = uuid4().hex
    with SessionLocal.begin() as db:
        location = Location(name=f"test-{suffix}")
        user = User(
            email=f"test-{suffix}@example.test",
            password_hash=auth.password_hash.hash(PASSWORD),
        )
        db.add_all([location, user])
        db.flush()
        db.add(Membership(user_id=user.id, location_id=location.id, role="operator"))
        db.flush()
        values = (
            user.id,
            location.id,
            user.email,
            str(user.public_id),
            str(location.public_id),
        )
    try:
        yield values
    finally:
        with SessionLocal.begin() as db:
            db.query(AgentRun).filter(AgentRun.location_id == values[1]).delete()
            db.query(ProposalDecision).filter(
                ProposalDecision.location_id == values[1]
            ).delete()
            db.query(ProcurementProposal).filter(
                ProcurementProposal.location_id == values[1]
            ).delete()
            db.query(ProcurementPlan).filter(
                ProcurementPlan.location_id == values[1]
            ).delete()
            db.query(RiskReport).filter(RiskReport.location_id == values[1]).delete()
            db.query(ForecastRunSource).filter(
                ForecastRunSource.location_id == values[1]
            ).delete()
            db.query(ForecastPointRecord).filter(
                ForecastPointRecord.location_id == values[1]
            ).delete()
            db.query(ForecastRun).filter(ForecastRun.location_id == values[1]).delete()
            db.query(SnapshotBatch).filter(
                SnapshotBatch.location_id == values[1]
            ).delete()
            db.query(SnapshotDemand).filter(
                SnapshotDemand.location_id == values[1]
            ).delete()
            db.query(SnapshotInbound).filter(
                SnapshotInbound.location_id == values[1]
            ).delete()
            db.query(SnapshotSupplierTerm).filter(
                SnapshotSupplierTerm.location_id == values[1]
            ).delete()
            db.query(SnapshotItem).filter(
                SnapshotItem.location_id == values[1]
            ).delete()
            db.query(AnalysisSnapshot).filter(
                AnalysisSnapshot.location_id == values[1]
            ).delete()
            db.query(IdempotencyRecord).filter(
                IdempotencyRecord.location_id == values[1]
            ).delete()
            db.query(DemandObservation).filter(
                DemandObservation.location_id == values[1]
            ).delete()
            db.query(DemandImport).filter(
                DemandImport.location_id == values[1]
            ).delete()
            db.query(Inbound).filter(Inbound.location_id == values[1]).delete()
            db.query(WasteRecord).filter(WasteRecord.location_id == values[1]).delete()
            db.query(InventoryMovement).filter(
                InventoryMovement.location_id == values[1]
            ).delete()
            db.query(BatchExternalIdentity).filter(
                BatchExternalIdentity.location_id == values[1]
            ).delete()
            db.query(InventoryBatch).filter(
                InventoryBatch.location_id == values[1]
            ).delete()
            db.query(SupplierTerm).filter(
                SupplierTerm.location_id == values[1]
            ).delete()
            db.query(ItemExternalIdentity).filter(
                ItemExternalIdentity.location_id == values[1]
            ).delete()
            db.query(SupplierExternalIdentity).filter(
                SupplierExternalIdentity.location_id == values[1]
            ).delete()
            db.query(SourceParent).filter(
                SourceParent.location_id == values[1]
            ).delete()
            db.query(Item).filter(Item.location_id == values[1]).delete()
            db.query(Supplier).filter(Supplier.location_id == values[1]).delete()
            db.query(DataSource).filter(DataSource.location_id == values[1]).delete()
            db.query(AuthSession).filter(AuthSession.user_id == values[0]).delete()
            db.query(Membership).filter(Membership.user_id == values[0]).delete()
            db.query(User).filter(User.id == values[0]).delete()
            db.query(Location).filter(Location.id == values[1]).delete()
