import logging
import traceback

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.auth import SERVICE_UNAVAILABLE_MESSAGE
from app.config import get_settings
from app.repository import DataApiError, DataApiUnavailable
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


@app.exception_handler(DataApiUnavailable)
def handle_data_api_unavailable(request: Request, exc: DataApiUnavailable) -> JSONResponse:
    return JSONResponse({"detail": SERVICE_UNAVAILABLE_MESSAGE}, status_code=503)


@app.exception_handler(DataApiError)
def handle_data_api_error(request: Request, exc: DataApiError) -> JSONResponse:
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
