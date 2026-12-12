from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.auth import router as auth_router
from app.api.health import router as health_router
from app.api.market import router as market_router
from app.api.models import router as models_router
from app.api.signals import router as signals_router
from app.api.backtesting import router as backtesting_router
from app.api.news import router as news_router
from app.api.assistant import router as assistant_router
from app.api.portfolio import router as portfolio_router
from app.api.automation import router as automation_router
from app.api.instruments import router as instruments_router
from app.automation.runner import start_scheduler
from app.core.config import get_settings
from app.core.security import get_current_user

settings = get_settings()
@asynccontextmanager
async def lifespan(_app: FastAPI):
    start_scheduler()
    yield


app = FastAPI(
    title=settings.app_name,
    description="Market data, quantitative analysis, model evaluation and portfolio research API.",
    version="0.3.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)
app.include_router(health_router, prefix=settings.api_v1_prefix)
app.include_router(auth_router, prefix=settings.api_v1_prefix)
# All application data and compute endpoints require a valid bearer token.
protected = [Depends(get_current_user)]
app.include_router(market_router, prefix=settings.api_v1_prefix, dependencies=protected)
app.include_router(models_router, prefix=settings.api_v1_prefix, dependencies=protected)
app.include_router(signals_router, prefix=settings.api_v1_prefix, dependencies=protected)
app.include_router(backtesting_router, prefix=settings.api_v1_prefix, dependencies=protected)
app.include_router(news_router, prefix=settings.api_v1_prefix, dependencies=protected)
app.include_router(assistant_router, prefix=settings.api_v1_prefix)
app.include_router(portfolio_router, prefix=settings.api_v1_prefix)
app.include_router(automation_router, prefix=settings.api_v1_prefix, dependencies=protected)
app.include_router(instruments_router, prefix=settings.api_v1_prefix, dependencies=protected)


@app.get("/", tags=["system"])
def root() -> dict[str, str]:
    return {"name": settings.app_name, "docs": "/docs", "health": f"{settings.api_v1_prefix}/health",
            "readiness": f"{settings.api_v1_prefix}/ready"}
