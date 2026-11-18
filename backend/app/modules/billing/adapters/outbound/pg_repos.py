"""Re-export billing PostgreSQL repository adapters for bootstrap wiring."""

from app.modules.billing.adapters.outbound.context_repos import (
    PostgresHouseholdContextQuery,
    PostgresMeterReadingRepository,
    PostgresVehicleRepository,
)
from app.modules.billing.adapters.outbound.debt_receipt_repos import (
    PostgresCongNoRepository,
    PostgresPhieuThuRepository,
)
from app.modules.billing.adapters.outbound.fee_period_repos import (
    PostgresDotThuRepository,
    PostgresKhoanThuRepository,
)

__all__ = [
    "PostgresCongNoRepository",
    "PostgresDotThuRepository",
    "PostgresHouseholdContextQuery",
    "PostgresKhoanThuRepository",
    "PostgresMeterReadingRepository",
    "PostgresPhieuThuRepository",
    "PostgresVehicleRepository",
]
