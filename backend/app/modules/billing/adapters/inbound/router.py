"""Aggregating FastAPI router for the billing bounded context."""

from fastapi import APIRouter

from app.modules.billing.adapters.inbound.debts_receipts_router import (
    router as debts_receipts_router,
)
from app.modules.billing.adapters.inbound.fees_periods_router import (
    router as fees_periods_router,
)
from app.modules.billing.adapters.inbound.vehicles_meters_router import (
    router as vehicles_meters_router,
)

router = APIRouter(prefix="/api/v1", tags=["Thu phí & Hóa đơn"])
router.include_router(fees_periods_router)
router.include_router(debts_receipts_router)
router.include_router(vehicles_meters_router)
