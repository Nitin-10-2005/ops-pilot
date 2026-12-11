from contextlib import asynccontextmanager
import json
import logging
from time import perf_counter

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram

from backend.api.v1.auth import router as auth_router
from backend.api.v1.forecasts import router as forecasts_router
from backend.api.v1.health import router as health_router
from backend.api.v1.inventory import router as inventory_router
from backend.api.v1.operations import router as operations_router
from backend.db import engine
from backend.deployment import synthetic_mode, verify_demo
from backend.domain_errors import DomainError
from backend.metrics import exposition
from backend.security import trusted_origin

requests_total = Counter("opspilot_http_requests", "HTTP requests", ("method", "route", "status"))
request_duration = Histogram("opspilot_http_duration_seconds", "HTTP request duration", ("route",))
standard_methods = frozenset({"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"})
logger = logging.getLogger("uvicorn.error")

@asynccontextmanager
async def lifespan(_app: FastAPI):
    trusted_origin()
    if synthetic_mode():
        with engine().connect() as connection:
            verify_demo(connection, verify_file=True)
    yield


app = FastAPI(title="OpsPilot", lifespan=lifespan)
for router in (health_router, auth_router, forecasts_router, inventory_router, operations_router):
    app.include_router(router, prefix="/api/v1")


@app.exception_handler(DomainError)
async def domain_error(_request: Request, error: DomainError) -> JSONResponse:
    return JSONResponse(status_code=error.status_code, content={"detail": str(error)})


@app.exception_handler(RequestValidationError)
async def invalid_request(_request: Request, error: RequestValidationError) -> JSONResponse:
    fields = [
        {key: issue[key] for key in ("loc", "msg", "type")}
        for issue in error.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": fields})


@app.middleware("http")
async def prevent_api_caching(request: Request, call_next):
    started = perf_counter()
    response = None
    try:
        response = await call_next(request)
    finally:
        route = getattr(request.scope.get("route"), "path", "unmatched")
        if route != "/metrics":
            status = response.status_code if response else 500
            elapsed = perf_counter() - started
            method = request.method if request.method in standard_methods else "OTHER"
            requests_total.labels(method, route, str(status)).inc()
            request_duration.labels(route).observe(elapsed)
            logger.info(json.dumps({"event": "http", "method": method, "route": route,
                                    "status": status, "duration_ms": round(elapsed * 1000, 1)}))
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/metrics", include_in_schema=False)
def metrics() -> Response:
    return Response(content=exposition(), headers={"Content-Type": CONTENT_TYPE_LATEST})
