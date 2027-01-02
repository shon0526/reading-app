import logging
import traceback

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError, InterfaceError, OperationalError, SQLAlchemyError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError

from app.auth import SERVICE_UNAVAILABLE_MESSAGE
from app.config import get_settings
from app.routers.items import create_items_router

SERVER_ERROR_MESSAGE = "サーバーエラーが発生しました"

logger = logging.getLogger(__name__)

app = FastAPI(title="reading-app API")


def _server_error() -> JSONResponse:
    return JSONResponse({"detail": SERVER_ERROR_MESSAGE}, status_code=500)


@app.middleware("http")
async def handle_unexpected_error(request: Request, call_next):
    try:
        return await call_next(request)
    except Exception as e:
        logger.error(
            "%s %s %s\n%s",
            request.method,
            request.url.path,
            type(e).__name__,
            "".join(traceback.format_tb(e.__traceback__)),
        )
        return _server_error()


app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origin_list,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)


def _is_db_unavailable(exc: SQLAlchemyError) -> bool:
    if isinstance(exc, DBAPIError) and exc.connection_invalidated:
        return True
    return isinstance(exc, (OperationalError, InterfaceError, PoolTimeoutError))


@app.exception_handler(SQLAlchemyError)
def handle_db_error(request: Request, exc: SQLAlchemyError) -> JSONResponse:
    # 例外の本文には、保存しようとした値が入ることがあるため出さない
    sqlstate = getattr(getattr(exc, "orig", None), "sqlstate", None)
    logger.error("DB error: %s sqlstate=%s", type(exc).__name__, sqlstate)
    if _is_db_unavailable(exc):
        return JSONResponse({"detail": SERVICE_UNAVAILABLE_MESSAGE}, status_code=503)
    return _server_error()


def _encodable(part: str | int) -> str | int:
    return part.encode(errors="replace").decode() if isinstance(part, str) else part


@app.exception_handler(RequestValidationError)
def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    detail = [
        {"type": e["type"], "loc": [_encodable(p) for p in e["loc"]], "msg": e["msg"]}
        for e in exc.errors()
    ]
    return JSONResponse({"detail": detail}, status_code=422)


app.include_router(create_items_router("book"), prefix="/api/books", tags=["books"])
app.include_router(create_items_router("site"), prefix="/api/sites", tags=["sites"])


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
