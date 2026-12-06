import asyncio
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api import routes
from src.api.accounts import router as accounts_router
from src.api.assistant import router as assistant_router
from src.api.auth import router as auth_router
from src.api.cases import router as cases_router
from src.api.cover import router as cover_router
from src.api.datachange import router as datachange_router
from src.api.directory import router as directory_router
from src.api.routes import router
from src.api.threads import router as threads_router
from src.api.timetable import router as timetable_router
from src.config import get_settings
from src.core.approval_config import get_approval_config
from src.core.errors import register_error_handlers
from src.services.llm import configure_tracing, is_placeholder, mode_info, tracing_info


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    get_approval_config()
    print(f"Starting {settings.app_name} in {settings.app_env} mode")
    info = mode_info()
    if info["agent_mode"] == "llm":
        print(
            f"Trợ lý: LLM thật ({info['llm_provider']}, generate={info['model_generate']}, "
            f"classify={info['model_classify']}, effort={info['reasoning_effort'] or 'mặc định'})"
        )
    else:
        print("Trợ lý: tắt (chưa có OPENAI_API_KEY thật); phần còn lại của ứng dụng chạy bình thường")
    tracing_on = configure_tracing(settings)
    if settings.langchain_tracing_v2 and is_placeholder(settings.langchain_api_key):
        print("Cảnh báo: LANGCHAIN_TRACING_V2=true nhưng LANGCHAIN_API_KEY là chuỗi mẫu; đặt LANGCHAIN_TRACING_V2=false")
    elif tracing_on:
        print(f"Tracing: LangSmith (project={settings.langchain_project.strip() or 'ai20k-agent'})")
    from src.services import policy_index

    asyncio.get_running_loop().run_in_executor(None, policy_index.active_index)
    from src.core import bell
    from src.services import chat_threads, cover

    bell.check_config()
    sweeper = None
    if settings.cover_sweep_minutes > 0 and settings.app_env != "test":
        sweeper = asyncio.create_task(cover.sweep_loop(settings.cover_sweep_minutes))
    async with chat_threads.persist(routes.agent, settings.database_url) as persistent:
        if not persistent:
            print("Trợ lý: câu hỏi chờ xác nhận chỉ ở trong bộ nhớ (không phải Postgres), chỉ chạy một worker")
        yield
    if sweeper is not None:
        sweeper.cancel()
    print("Shutting down...")


app = FastAPI(
    title="P-069 Absence Agent",
    description="Trợ lý điều phối vắng mặt và dạy thay (LangGraph + FastAPI)",
    version="1.0.0",
    lifespan=lifespan,
)

settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins.split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

register_error_handlers(app)
app.include_router(auth_router, prefix="/api/v1")
app.include_router(accounts_router, prefix="/api/v1")
app.include_router(cases_router, prefix="/api/v1")
app.include_router(cover_router, prefix="/api/v1")
app.include_router(threads_router, prefix="/api/v1")
app.include_router(directory_router, prefix="/api/v1")
app.include_router(timetable_router, prefix="/api/v1")
app.include_router(assistant_router, prefix="/api/v1")
app.include_router(datachange_router, prefix="/api/v1")
app.include_router(router, prefix="/api/v1")


@app.get("/health")
async def health():
    """Không có key hay bí mật nào: chỉ chế độ Trợ lý (llm/disabled), tên model, cách tìm quy chế."""
    from src.packs import get_pack
    from src.services import policy_index

    return {"status": "ok", "env": get_settings().app_env, **mode_info(), **tracing_info(), **policy_index.status(get_pack())}


REVALIDATE = "no-cache"
KEEP = "public, max-age=31536000, immutable"


def mount_frontend(application: FastAPI, dist: str | None) -> bool:
    from pathlib import Path

    from fastapi import HTTPException
    from fastapi.responses import FileResponse

    root = Path(dist).resolve() if dist else None
    if root is None or not (root / "index.html").is_file():
        return False

    @application.get("/{path:path}", include_in_schema=False)
    async def spa(path: str) -> FileResponse:
        if path == "api" or path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Không tìm thấy")
        target = (root / path).resolve()
        if path and target.is_file() and target.is_relative_to(root):
            hashed = target.is_relative_to(root / "assets")
            return FileResponse(target, headers={"Cache-Control": KEEP if hashed else REVALIDATE})
        return FileResponse(root / "index.html", headers={"Cache-Control": REVALIDATE})

    return True


mount_frontend(app, os.environ.get("FRONTEND_DIST"))
