"""分析相关API"""
import asyncio
from fastapi import APIRouter, Query, BackgroundTasks
from typing import Optional

from app.schemas.schemas import DropAnalysisRequest, DropAnalysisResponse
from app.services.analyzer import run_analysis, get_kline_with_highs
from app.services.quote_fetcher import get_progress, _reset_progress

router = APIRouter(prefix="/api/analysis", tags=["分析"])


@router.post("/drop")
async def analyze_drop(req: DropAnalysisRequest, background_tasks: BackgroundTasks):
    """执行高点回落分析（后台执行）"""
    progress = get_progress()
    if progress.get("status") == "running":
        return {"message": "已有任务在运行中", "progress": progress}
    
    # 重置进度，确保前端不会误读旧的"completed"状态
    _reset_progress()
    
    # 启动后台分析
    background_tasks.add_task(
        run_analysis,
        date_start=req.date_start,
        date_end=req.date_end,
        drop_min=req.drop_min or 28.0,
        drop_max=req.drop_max or 38.0,
        min_market_cap=req.min_market_cap or 0,
    )
    return {"message": "分析任务已启动", "status": "running"}


@router.get("/drop/result")
async def get_latest_analysis():
    """获取最近一次分析结果（从数据库读取）"""
    from app.database import async_session
    from app.models.models import AnalysisResult
    from sqlalchemy import select, desc
    import json

    async with async_session() as session:
        # 获取分析日期
        result = await session.execute(
            select(AnalysisResult.analysis_date)
            .order_by(desc(AnalysisResult.id))
            .limit(1)
        )
        analysis_date = result.scalar()
        if not analysis_date:
            return {"total": 0, "items": []}

        # 获取该次分析的所有结果
        result = await session.execute(
            select(AnalysisResult)
            .where(AnalysisResult.analysis_date == analysis_date)
            .order_by(AnalysisResult.drop_pct)
        )
        results = result.scalars().all()

        items = []
        for r in results:
            high_points = []
            if r.all_high_points:
                try:
                    high_points = json.loads(r.all_high_points)
                except Exception:
                    pass

            items.append({
                "ts_code": r.ts_code,
                "name": r.name,
                "industry": r.industry,
                "sector": r.sector,
                "high_price": r.high_price,
                "high_date": r.high_date,
                "current_price": r.current_price,
                "drop_pct": r.drop_pct,
                "total_mv": r.total_mv,
                "circ_mv": r.circ_mv,
                "all_high_points": high_points,
            })

        return {
            "total": len(items),
            "analysis_date": analysis_date,
            "date_start": results[0].date_start if results else "",
            "date_end": results[0].date_end if results else "",
            "drop_min": results[0].drop_min if results else 0,
            "drop_max": results[0].drop_max if results else 0,
            "items": items,
        }


@router.get("/stock/{ts_code}/kline")
async def get_stock_kline(
    ts_code: str,
    date_start: Optional[str] = Query(None),
    date_end: Optional[str] = Query(None),
):
    """获取单只股票K线 + 高点标记"""
    from datetime import datetime, timedelta
    if not date_end:
        date_end = datetime.now().strftime("%Y-%m-%d")
    if not date_start:
        date_start = (datetime.now() - timedelta(days=180)).strftime("%Y-%m-%d")

    result = await get_kline_with_highs(ts_code, date_start, date_end)
    return result


@router.get("/progress")
async def get_analysis_progress():
    """获取分析/任务进度"""
    return get_progress()
