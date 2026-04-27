"""FastAPI应用入口"""
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.database import init_db
from app.api import market, analysis, stock
from app.services.scheduler import start_fetch_job, stop_fetch_job, is_fetch_running

# 日志配置
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    # 启动
    logger.info("🚀 股票分析系统启动中...")
    await init_db()
    logger.info("✅ 数据库初始化完成")

    # 检查上次抓取状态，自动恢复
    running = await is_fetch_running()
    if running:
        await start_fetch_job()
        logger.info("✅ 已恢复实时抓取任务")

    yield

    # 关闭
    await stop_fetch_job()
    logger.info("👋 股票分析系统已关闭")


app = FastAPI(
    title="A股股票数据分析系统",
    description="实时行情抓取 · 高点回落分析 · 板块行业查询",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS - 允许前端访问
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册路由
app.include_router(market.router)
app.include_router(analysis.router)
app.include_router(stock.router)


# 挂载前端静态文件（Docker 构建后位于 /app/frontend/dist）
_frontend_dist = Path(__file__).parent.parent / "frontend" / "dist"
if _frontend_dist.exists():
    app.mount("/", StaticFiles(directory=str(_frontend_dist), html=True), name="frontend")


@app.get("/")
async def root():
    return {
        "name": "A股股票数据分析系统",
        "version": "1.0.0",
        "docs": "/docs",
    }


@app.get("/api/health")
async def health():
    return {"status": "ok"}
