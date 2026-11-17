import logging
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from sqlalchemy.exc import DataError

from app.config.settings import Settings
from app.modules.audit.adapters.inbound.router import router as audit_router
from app.modules.billing.adapters.inbound.router import router as billing_router
from app.modules.identity.adapters.inbound.router import router as identity_router
from app.modules.reporting.adapters.inbound.router import router as reporting_router
from app.modules.residence.adapters.inbound.router import router as residence_router
from app.shared.adapters.logging.loki_json import configure_json_logging
from app.shared.domain.exceptions import DomainException

configure_json_logging()
logger = logging.getLogger("bluemoon.api")

HTTP_REQUESTS = Counter(
    "bluemoon_http_requests_total",
    "Total HTTP requests",
    ["method", "path", "status"],
)
HTTP_LATENCY = Histogram(
    "bluemoon_http_request_duration_seconds",
    "HTTP request latency",
    ["method", "path"],
)

settings = Settings()

_is_prod = settings.app_env.lower() == "production"

app = FastAPI(
    title="BlueMoon-FMS API",
    version="0.2.0",
    description="Hệ thống Quản lý Thu phí Chung cư BlueMoon (Modular Hexagonal Monolith)",
    docs_url=None if _is_prod else "/api/docs",
    redoc_url=None if _is_prod else "/api/redoc",
    openapi_url=None if _is_prod else "/api/openapi.json",
)


@app.middleware("http")
async def observability_middleware(request: Request, call_next):
    req_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
    start = time.perf_counter()
    response = await call_next(request)
    elapsed = time.perf_counter() - start
    route_path = request.url.path
    if route_path != "/metrics":
        HTTP_REQUESTS.labels(request.method, route_path, str(response.status_code)).inc()
        HTTP_LATENCY.labels(request.method, route_path).observe(elapsed)
        logger.info(
            f"{request.method} {route_path}",
            extra={
                "request_id": req_id,
                "status_code": response.status_code,
                "latency_ms": round(elapsed * 1000, 2),
            },
        )
    response.headers["X-Request-ID"] = req_id
    return response


@app.exception_handler(DomainException)
async def domain_exception_handler(_: Request, exc: DomainException) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    if _is_prod:
        return JSONResponse(status_code=422, content={"detail": "Dữ liệu đầu vào không hợp lệ."})
    sanitized = [{"loc": err.get("loc"), "msg": err.get("msg")} for err in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": sanitized})


@app.exception_handler(DataError)
@app.exception_handler(OverflowError)
async def overflow_data_exception_handler(_: Request, exc: Exception) -> JSONResponse:
    logger.warning("Database data/integer range error: %s", type(exc).__name__)
    return JSONResponse(
        status_code=422,
        content={"detail": "Giá trị tham số vượt quá giới hạn cho phép."},
    )


app.include_router(identity_router)
app.include_router(audit_router)
app.include_router(residence_router)
app.include_router(billing_router)
app.include_router(reporting_router)


@app.get("/api/v1/health", tags=["System"], summary="Kiểm tra trạng thái API")
def health_check() -> dict[str, str]:
    """Trả về trạng thái hoạt động của dịch vụ FastAPI cho Docker healthcheck."""
    return {"status": "ok", "service": settings.app_name, "env": settings.app_env}


@app.get("/metrics", include_in_schema=False)
def metrics() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
