from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.database import init_db
from app.middleware import AuthMiddleware, ErrorHandlerMiddleware, RequestIdMiddleware
from app.routers.tasks import router as task_router
from app.routers.files import router as file_router
from app.routers.runs import router as run_router
from app.routers.results import router as result_router
from app.routers.reviews import router as review_router
from app.routers.workpapers import router as workpaper_router
from app.routers.vouchers import router as voucher_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: init db, seed registries, start worker
    await init_db()
    from app.database import async_session
    from app.services.registry import seed_schemas, seed_prompts
    async with async_session() as db:
        await seed_schemas(db)
        await seed_prompts(db)
    from app.services.run import run_worker
    worker_task = asyncio.create_task(run_worker())
    yield
    # Shutdown: cancel worker
    worker_task.cancel()
    try:
        await worker_task
    except asyncio.CancelledError:
        pass


app = FastAPI(
    title="AuditFlow",
    version="0.1.0",
    lifespan=lifespan,
)

# Middleware execution is last-added first.
# Auth and utility middleware added first (executed later)
app.add_middleware(AuthMiddleware)
app.add_middleware(RequestIdMiddleware)
app.add_middleware(ErrorHandlerMiddleware)

# CORS added last so it executes first — handles OPTIONS preflight before auth
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8501", "http://127.0.0.1:8501"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Routers
app.include_router(task_router, prefix="/api/v1")
app.include_router(file_router, prefix="/api/v1")
app.include_router(run_router, prefix="/api/v1")
app.include_router(result_router, prefix="/api/v1")
app.include_router(review_router, prefix="/api/v1")
app.include_router(workpaper_router, prefix="/api/v1")
app.include_router(voucher_router, prefix="/api/v1")


@app.get("/health")
async def health():
    return {"status": "ok"}
