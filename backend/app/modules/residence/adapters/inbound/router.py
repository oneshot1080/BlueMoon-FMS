"""Aggregating FastAPI router for the residence bounded context."""

from fastapi import APIRouter

from app.modules.residence.adapters.inbound.apartments_households_router import (
    router as apartments_households_router,
)
from app.modules.residence.adapters.inbound.residents_router import router as residents_router
from app.modules.residence.adapters.inbound.temp_residence_router import (
    router as temp_residence_router,
)

router = APIRouter(prefix="/api/v1", tags=["Căn hộ & Hộ khẩu"])
router.include_router(apartments_households_router)
router.include_router(residents_router)
router.include_router(temp_residence_router)
