"""股票查询API"""
from typing import List, Optional
from fastapi import APIRouter, Query, Depends, Body, BackgroundTasks
from sqlalchemy import select, or_, func
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel

from app.database import get_db, async_session
from app.models.models import Stock, RealtimeQuote, DailyQuote
from app.schemas.schemas import SearchItem, SearchResponse, StockInfo
from app.services.quote_fetcher import (
    _fetch_realtime_quote, _fetch_stock_info, _fetch_kline,
    update_all_data, update_all_realtime_data, fetch_kline_background, init_stock_list,
    get_progress,
)
router = APIRouter(prefix="/api/stock", tags=["股票"])


@router.get("/search", response_model=SearchResponse)
async def search_stock(q: str = Query(..., min_length=1), db: AsyncSession = Depends(get_db)):
    """搜索股票（支持代码或名称模糊匹配）"""
    q_upper = q.upper().strip()
    query = select(Stock).where(
        or_(
            Stock.ts_code.contains(q_upper),
            Stock.name.contains(q),
            Stock.ts_code.startswith(q),
        )
    ).limit(20)

    result = await db.execute(query)
    stocks = result.scalars().all()

    items = [
        SearchItem(
            ts_code=s.ts_code,
            name=s.name,
            market=s.market,
            industry=s.industry,
        )
        for s in stocks
    ]

    return SearchResponse(items=items)


@router.get("/{ts_code}/info")
async def get_stock_detail(ts_code: str, db: AsyncSession = Depends(get_db)):
    """获取股票详细信息（基本信息 + 实时行情 + K线概况）"""
    # 基本信息
    result = await db.execute(select(Stock).where(Stock.ts_code == ts_code))
    stock = result.scalar_one_or_none()

    if not stock:
        return {"error": "股票不存在", "ts_code": ts_code}

    # 先从数据库读实时行情
    rt_result = await db.execute(
        select(RealtimeQuote).where(RealtimeQuote.ts_code == ts_code)
    )
    realtime = rt_result.scalar_one_or_none()
    
    # 如果数据库没有实时行情，尝试从API获取
    if not realtime or not realtime.price:
        rt_data = await _fetch_realtime_quote(ts_code)
        if rt_data:
            realtime = type('Realtime', (), rt_data)()
    
    # 获取K线数据概况（最近30天）
    kline_data = []
    kline_result = await db.execute(
        select(DailyQuote)
        .where(DailyQuote.ts_code == ts_code)
        .order_by(DailyQuote.trade_date.desc())
        .limit(120)
    )
    quotes = kline_result.scalars().all()
    if quotes:
        kline_data = [
            {
                "date": q.trade_date,
                "open": q.open,
                "close": q.close,
                "high": q.high,
                "low": q.low,
                "volume": q.volume,
                "amount": q.amount,
                "pct_chg": q.pct_chg,
                "turnover": q.turnover,
            }
            for q in reversed(quotes)  # 按日期正序
        ]

    rt_dict = None
    if realtime:
        rt_dict = {
            "price": getattr(realtime, 'price', 0),
            "change_pct": getattr(realtime, 'change_pct', 0),
            "open": getattr(realtime, 'open', 0),
            "high": getattr(realtime, 'high', 0),
            "low": getattr(realtime, 'low', 0),
            "pre_close": getattr(realtime, 'pre_close', 0),
            "volume": getattr(realtime, 'volume', 0),
            "amount": getattr(realtime, 'amount', 0),
            "turnover": getattr(realtime, 'turnover', 0),
            "total_mv": getattr(realtime, 'total_mv', 0),
            "circ_mv": getattr(realtime, 'circ_mv', 0),
        }

    return {
        "ts_code": stock.ts_code,
        "name": stock.name,
        "market": stock.market,
        "industry": stock.industry,
        "eastmoney_industry": stock.eastmoney_industry,
        "sector": stock.sector,
        "total_mv": stock.total_mv,
        "circ_mv": stock.circ_mv,
        "realtime": rt_dict,
        "klines": kline_data,
    }


@router.post("/update-all")
async def update_all(background_tasks: BackgroundTasks):
    """统一更新所有数据：实时行情 + K线 + 行业市值（后台执行）"""
    progress = get_progress()
    if progress.get("status") == "running":
        return {"message": "已有任务在运行中", "progress": progress}
    
    background_tasks.add_task(update_all_data)
    return {"message": "全量数据更新任务已启动（实时+K线+行业）"}


@router.post("/update-realtime")
async def update_realtime_data(background_tasks: BackgroundTasks):
    """更新全部A股实时数据（后台执行）"""
    progress = get_progress()
    if progress.get("status") == "running":
        return {"message": "已有任务在运行中", "progress": progress}
    
    background_tasks.add_task(update_all_realtime_data)
    return {"message": "实时数据更新任务已启动"}


@router.post("/fetch-kline")
async def fetch_kline_data(background_tasks: BackgroundTasks):
    """后台获取全部股票K线数据"""
    progress = get_progress()
    if progress.get("status") == "running":
        return {"message": "已有任务在运行中", "progress": progress}
    
    background_tasks.add_task(fetch_kline_background)
    return {"message": "K线数据获取任务已启动"}


@router.get("/progress")
async def get_task_progress():
    """获取当前任务进度"""
    progress = get_progress()
    return progress


@router.post("/init")
async def init_stocks():
    """初始化股票列表（使用预置127只A股，兼容旧接口）"""
    await init_stock_list()
    return {"message": "股票列表初始化完成"}


@router.post("/update-info")
async def update_stock_info():
    """更新股票行业/板块信息"""
    from app.services.quote_fetcher import update_stock_info_batch
    await update_stock_info_batch()
    return {"message": "行业信息更新任务已启动"}


@router.post("/update-cap")
async def update_market_cap():
    """更新市值数据"""
    from app.services.quote_fetcher import update_market_cap_batch
    await update_market_cap_batch()
    return {"message": "市值更新任务已启动"}


class FetchDailyRequest(BaseModel):
    ts_codes: Optional[List[str]] = None
    days: int = 250


@router.post("/fetch-daily")
async def fetch_daily_data(req: FetchDailyRequest = Body(default=FetchDailyRequest())):
    """抓取日K线数据"""
    from app.services.quote_fetcher import fetch_and_save_daily_batch

    ts_codes = req.ts_codes
    if not ts_codes:
        async with async_session() as session:
            result = await session.execute(select(Stock.ts_code).limit(100))
            ts_codes = [r[0] for r in result.fetchall()]

    await fetch_and_save_daily_batch(ts_codes, req.days)
    return {"message": f"日K线数据抓取完成，共 {len(ts_codes)} 只"}


@router.get("/stats")
async def get_stock_stats(db: AsyncSession = Depends(get_db)):
    """获取数据统计"""
    # 股票总数
    stock_count = await db.execute(select(func.count(Stock.ts_code)))
    total_stocks = stock_count.scalar() or 0
    
    # 有实时行情的数量
    rt_count = await db.execute(select(func.count(RealtimeQuote.ts_code)))
    total_realtime = rt_count.scalar() or 0
    
    # 有K线数据的股票数量
    kline_count = await db.execute(
        select(func.count(func.distinct(DailyQuote.ts_code)))
    )
    total_kline = kline_count.scalar() or 0
    
    # K线总记录数
    kline_total = await db.execute(select(func.count(DailyQuote.id)))
    total_kline_records = kline_total.scalar() or 0
    
    return {
        "total_stocks": total_stocks,
        "total_realtime": total_realtime,
        "total_kline_stocks": total_kline,
        "total_kline_records": total_kline_records,
    }
