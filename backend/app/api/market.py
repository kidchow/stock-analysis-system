"""行情相关API"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.models import RealtimeQuote, Stock
from app.schemas.schemas import RealtimeQuoteItem, RealtimeQuoteResponse, FetchStatusResponse, FetchToggleRequest
from app.services.scheduler import start_fetch_job, stop_fetch_job, is_fetch_running
from app.services.quote_fetcher import get_fetch_status

router = APIRouter(prefix="/api/market", tags=["行情"])


@router.get("/realtime", response_model=RealtimeQuoteResponse)
async def get_realtime_quotes(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    sort_by: str = Query("change_pct", description="排序字段"),
    sort_order: str = Query("desc", description="asc/desc"),
    db: AsyncSession = Depends(get_db),
):
    """获取实时行情列表（分页）"""
    # 基础查询
    query = select(RealtimeQuote, Stock.industry, Stock.eastmoney_industry).outerjoin(
        Stock, RealtimeQuote.ts_code == Stock.ts_code
    )

    # 排序
    sort_col = getattr(RealtimeQuote, sort_by, RealtimeQuote.change_pct)
    if sort_order == "asc":
        query = query.order_by(sort_col.asc())
    else:
        query = query.order_by(sort_col.desc())

    # 总数
    count_query = select(func.count(RealtimeQuote.ts_code))
    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0

    # 分页
    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    rows = result.fetchall()

    items = []
    for row in rows:
        quote = row[0]
        industry = row[1]
        sector = row[2]
        items.append(RealtimeQuoteItem(
            ts_code=quote.ts_code,
            name=quote.name,
            price=quote.price,
            change_pct=quote.change_pct,
            open=quote.open,
            high=quote.high,
            low=quote.low,
            pre_close=quote.pre_close,
            volume=quote.volume,
            amount=quote.amount,
            turnover=quote.turnover,
            total_mv=quote.total_mv,
            circ_mv=quote.circ_mv,
            industry=industry,
            sector=sector,
            updated_at=quote.updated_at,
        ))

    return RealtimeQuoteResponse(
        total=total,
        page=page,
        page_size=page_size,
        items=items,
    )


@router.get("/realtime/{ts_code}", response_model=RealtimeQuoteItem)
async def get_realtime_quote(ts_code: str, db: AsyncSession = Depends(get_db)):
    """获取单只股票实时行情"""
    result = await db.execute(
        select(RealtimeQuote, Stock.industry, Stock.eastmoney_industry)
        .outerjoin(Stock, RealtimeQuote.ts_code == Stock.ts_code)
        .where(RealtimeQuote.ts_code == ts_code)
    )
    row = result.fetchone()
    if not row:
        return {"error": "股票不存在"}

    quote = row[0]
    return RealtimeQuoteItem(
        ts_code=quote.ts_code,
        name=quote.name,
        price=quote.price,
        change_pct=quote.change_pct,
        open=quote.open,
        high=quote.high,
        low=quote.low,
        pre_close=quote.pre_close,
        volume=quote.volume,
        amount=quote.amount,
        turnover=quote.turnover,
        total_mv=quote.total_mv,
        circ_mv=quote.circ_mv,
        industry=row[1],
        sector=row[2],
        updated_at=quote.updated_at,
    )


@router.get("/fetch/status", response_model=FetchStatusResponse)
async def get_fetch_status_api():
    """获取抓取状态"""
    status = await get_fetch_status()
    return FetchStatusResponse(**status)


@router.post("/fetch/toggle")
async def toggle_fetch(req: FetchToggleRequest):
    """开启/关闭实时抓取"""
    if req.enable:
        await start_fetch_job()
        return {"message": "实时抓取已开启", "is_running": True}
    else:
        await stop_fetch_job()
        return {"message": "实时抓取已暂停", "is_running": False}
