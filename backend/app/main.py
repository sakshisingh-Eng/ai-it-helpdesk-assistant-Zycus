"""App startup. Run from the repo root:
    py -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import router
from app.db.database import init_db
from app.services.settings import BACKEND_DIR

FRONTEND_DIR = BACKEND_DIR.parent / "frontend"
log = logging.getLogger("helpdesk")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="IT Helpdesk Assistant", lifespan=lifespan)


# FastAPI's default 422 error echoes the request body back. The body may hold a
# password, so we return a generic message instead and never include the input.
@app.exception_handler(RequestValidationError)
async def validation_error(_request: Request, _exc: RequestValidationError):
    return JSONResponse(status_code=422,
                        content={"detail": "Invalid request. Check the field lengths and values."})


@app.exception_handler(Exception)
async def unexpected_error(_request: Request, exc: Exception):
    # Log only the error type, not the message or traceback text (could hold user input).
    log.error("Unhandled error: %s", type(exc).__name__)
    return JSONResponse(status_code=500,
                        content={"detail": "Something went wrong. Please try again or contact IT."})


app.include_router(router)
app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
