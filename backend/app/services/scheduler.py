"""定时任务调度管理"""
import logging
from datetime import datetime

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

from app.config import FETCH_INTERVAL_SECONDS
from app.services.quote_fetcher import (
    fetch_and_save_realtime, get_fetch_status, set_fetch_running
)

logger = logging.getLogger(__name__)

# 全局调度器
scheduler = AsyncIOScheduler()
_job = None


async def start_fetch_job():
    """启动实时行情抓取定时任务"""
    global _job

    if _job and _job.running:
        logger.info("实时抓取任务已在运行")
        return

    _job = scheduler.add_job(
        _fetch_job_wrapper,
        trigger=IntervalTrigger(seconds=FETCH_INTERVAL_SECONDS),
        id="realtime_fetch",
        name="实时行情抓取",
        replace_existing=True,
    )

    if not scheduler.running:
        scheduler.start()

    await set_fetch_running(True)
    logger.info(f"实时抓取任务已启动，间隔 {FETCH_INTERVAL_SECONDS}秒")


async def stop_fetch_job():
    """停止实时行情抓取"""
    global _job

    if _job:
        _job.remove()
        _job = None

    await set_fetch_running(False)
    logger.info("实时抓取任务已停止")


async def _fetch_job_wrapper():
    """任务包装，捕获异常"""
    try:
        status = await get_fetch_status()
        if not status["is_running"]:
            return
        await fetch_and_save_realtime()
    except Exception as e:
        logger.error(f"定时抓取任务异常: {e}")


async def is_fetch_running() -> bool:
    """查询抓取是否在运行"""
    status = await get_fetch_status()
    return status["is_running"]
