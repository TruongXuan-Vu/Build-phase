import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api.auth import router as auth_router
from src.api.cases import router as cases_router
from src.api.delegations import router as delegations_router
from src.api.directory import router as directory_router
from src.api.routes import router
from src.api.threads import router as threads_router
from src.config import get_settings
from src.core.approval_config import get_approval_config
from src.core.errors import register_error_handlers
from src.services.llm import is_placeholder, mode_info


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    get_approval_config()  # pack (PACK_PATH) sai thì dừng ngay lúc khởi động, không đợi request đầu tiên
    print(f"Starting {settings.app_name} in {settings.app_env} mode")
    info = mode_info()
    if info["agent_mode"] == "llm":
        print(
            f"Trợ lý: LLM thật ({info['llm_provider']}, generate={info['model_generate']}, "
            f"classify={info['model_classify']}, effort={info['reasoning_effort'] or 'mặc định'})"
        )
    else:
        print("Trợ lý: offline (luật tất định, chưa có OPENAI_API_KEY thật)")
    if settings.langchain_tracing_v2 and is_placeholder(settings.langchain_api_key):
        print("Cảnh báo: LANGCHAIN_TRACING_V2=true nhưng LANGCHAIN_API_KEY là chuỗi mẫu; đặt LANGCHAIN_TRACING_V2=false")
    # Mở sẵn index quy chế (model embedding đã có trong cache, không tải) ở thread nền: request đầu không phải chờ
    from src.services import policy_index

    asyncio.get_running_loop().run_in_executor(None, policy_index.active_index)
    yield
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
app.include_router(cases_router, prefix="/api/v1")
app.include_router(delegations_router, prefix="/api/v1")
app.include_router(threads_router, prefix="/api/v1")
app.include_router(directory_router, prefix="/api/v1")
app.include_router(router, prefix="/api/v1")


@app.get("/health")
async def health():
    """Không có key hay bí mật nào: chỉ chế độ Trợ lý (llm/offline), tên model, cách tìm quy chế."""
    from src.packs import get_pack
    from src.services import policy_index

    return {"status": "ok", "env": settings.app_env, **mode_info(), **policy_index.status(get_pack())}
