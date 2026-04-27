"""高点回落分析引擎

分析策略：
- 从DailyQuote表获取日期区间内的K线数据
- 找到区间内最高价作为高点
- 计算当前价相对高点的回落幅度
- 支持跌幅区间筛选（如30%~38%）
"""
import json
import logging
from datetime import datetime, timedelta
from typing import List, Optional

from sqlalchemy import select, and_, text, func
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.config import DEFAULT_DATE_RANGE_DAYS, DEFAULT_DROP_MIN, DEFAULT_DROP_MAX
from app.database import async_session
from app.models.models import Stock, DailyQuote, RealtimeQuote, AnalysisResult
from app.schemas.schemas import DropAnalysisItem, HighPoint
from app.services.quote_fetcher import _set_progress, _reset_progress

logger = logging.getLogger(__name__)


def find_high_points(klines: list, window: int = 5) -> List[HighPoint]:
    """识别所有局部高点"""
    if len(klines) < window * 2 + 1:
        return []

    highs = []
    for i in range(window, len(klines) - window):
        range_highs = [klines[j]["high"] for j in range(i - window, i + window + 1)]
        if klines[i]["high"] == max(range_highs):
            if not highs or klines[i]["date"] != highs[-1].date:
                highs.append(HighPoint(
                    date=klines[i]["date"],
                    price=klines[i]["high"]
                ))

    return highs


def find_global_high(klines: list) -> Optional[HighPoint]:
    """找到区间内全局最高点"""
    if not klines:
        return None
    max_item = max(klines, key=lambda x: x["high"])
    return HighPoint(date=max_item["date"], price=max_item["high"])


async def run_analysis(
    date_start: Optional[str] = None,
    date_end: Optional[str] = None,
    drop_min: float = DEFAULT_DROP_MIN,
    drop_max: float = DEFAULT_DROP_MAX,
    min_market_cap: float = 0,
) -> dict:
    """执行高点回落分析
    
    Args:
        date_start: 分析开始日期
        date_end: 分析结束日期
        drop_min: 最小跌幅(%)，如30
        drop_max: 最大跌幅(%)，0表示不限，如38
        min_market_cap: 最小市值(亿)
    """
    if not date_end:
        date_end = datetime.now().strftime("%Y-%m-%d")
    if not date_start:
        date_start = (datetime.now() - timedelta(days=DEFAULT_DATE_RANGE_DAYS)).strftime("%Y-%m-%d")

    drop_desc = f"≥{drop_min}%" if drop_max <= 0 else f"{drop_min}%~{drop_max}%"
    logger.info(f"开始高点回落分析: {date_start} ~ {date_end}, 跌幅{drop_desc}")
    _set_progress("高点回落分析", 0, 0, "running", "正在读取股票数据...")

    async with async_session() as session:
        # 获取日期区间内有K线数据的股票
        result = await session.execute(
            select(DailyQuote.ts_code)
            .where(and_(
                DailyQuote.trade_date >= date_start,
                DailyQuote.trade_date <= date_end,
            ))
            .distinct()
        )
        ts_codes = [r[0] for r in result.fetchall()]

        total = len(ts_codes)
        if total == 0:
            _set_progress("高点回落分析", 0, 0, "completed",
                         "该日期区间内没有K线数据，请先获取K线数据")
            return {
                "total": 0,
                "date_start": date_start,
                "date_end": date_end,
                "drop_min": drop_min,
                "drop_max": drop_max,
                "items": [],
            }

        _set_progress("高点回落分析", total, 0, "running", f"共 {total} 只股票需分析")
        logger.info(f"共 {total} 只股票需要分析")

        items = []
        for idx, ts_code in enumerate(ts_codes):
            try:
                item = await _analyze_single_stock(
                    session, ts_code, date_start, date_end, drop_min, drop_max, min_market_cap
                )
                if item:
                    items.append(item)

                if (idx + 1) % 100 == 0 or idx + 1 == total:
                    _set_progress("高点回落分析", total, idx + 1, "running",
                                 f"分析中 {idx + 1}/{total}，已找到 {len(items)} 只回落股票")
                    logger.info(f"分析进度: {idx + 1}/{total}")

            except Exception as e:
                logger.warning(f"分析 {ts_code} 失败: {e}")

        # 按跌幅从大到小排序
        items.sort(key=lambda x: x.drop_pct, reverse=True)

        # 保存分析结果
        await _save_analysis_results(session, items, date_start, date_end, drop_min, drop_max)

        _set_progress("高点回落分析", total, total, "completed",
                     f"分析完成，找到 {len(items)} 只回落股票")

        return {
            "total": len(items),
            "date_start": date_start,
            "date_end": date_end,
            "drop_min": drop_min,
            "drop_max": drop_max,
            "items": [item.model_dump() for item in items],
        }


async def _analyze_single_stock(
    session, ts_code: str, date_start: str, date_end: str,
    drop_min: float, drop_max: float, min_market_cap: float
) -> Optional[DropAnalysisItem]:
    """分析单只股票"""
    # 获取日期区间内的K线数据
    result = await session.execute(
        select(DailyQuote)
        .where(and_(
            DailyQuote.ts_code == ts_code,
            DailyQuote.trade_date >= date_start,
            DailyQuote.trade_date <= date_end,
        ))
        .order_by(DailyQuote.trade_date)
    )
    quotes = result.scalars().all()

    if not quotes:
        return None

    # 构建K线列表
    klines = [
        {"date": q.trade_date, "high": q.high, "close": q.close, "low": q.low, "open": q.open}
        for q in quotes
    ]

    # 获取股票基本信息和实时行情
    stock_info = await session.execute(
        select(Stock).where(Stock.ts_code == ts_code)
    )
    stock = stock_info.scalar_one_or_none()
    
    rt_result = await session.execute(
        select(RealtimeQuote).where(RealtimeQuote.ts_code == ts_code)
    )
    rt = rt_result.scalar_one_or_none()

    # 市值
    total_mv = stock.total_mv if stock and stock.total_mv else 0
    circ_mv = stock.circ_mv if stock and stock.circ_mv else 0
    if total_mv == 0 and rt:
        total_mv = rt.total_mv or 0
        circ_mv = rt.circ_mv or 0
    if min_market_cap > 0 and total_mv < min_market_cap:
        return None

    # 名称
    name = stock.name if stock else ts_code
    if name == ts_code and rt:
        name = rt.name or ts_code

    # 找区间内全局最高点
    global_high = find_global_high(klines)
    if not global_high or global_high.price <= 0:
        return None

    # 当前价格：优先用实时行情，其次用K线最后一天收盘价
    current_price = klines[-1]["close"]
    if rt and rt.price and rt.price > 0:
        current_price = rt.price

    # 计算跌幅（负数表示下跌）
    drop_pct = round((current_price - global_high.price) / global_high.price * 100, 2)

    # 筛选跌幅区间
    abs_drop = abs(drop_pct)
    if abs_drop < drop_min:
        return None
    if drop_max > 0 and abs_drop > drop_max:
        return None

    # 找局部高点（K线数据>=11天才做）
    all_highs = find_high_points(klines) if len(klines) >= 11 else []

    return DropAnalysisItem(
        ts_code=ts_code,
        name=name,
        industry=stock.industry if stock else None,
        sector=stock.eastmoney_industry if stock else None,
        high_price=global_high.price,
        high_date=global_high.date,
        current_price=current_price,
        drop_pct=drop_pct,
        total_mv=total_mv,
        circ_mv=circ_mv,
        all_high_points=all_highs,
    )


async def _save_analysis_results(session, items: list, date_start: str, date_end: str, drop_min: float, drop_max: float):
    """保存分析结果到数据库"""
    await session.execute(text("DELETE FROM analysis_results"))

    for item in items:
        result = AnalysisResult(
            ts_code=item.ts_code,
            name=item.name,
            industry=item.industry,
            sector=item.sector,
            analysis_date=datetime.now().strftime("%Y-%m-%d"),
            date_start=date_start,
            date_end=date_end,
            high_price=item.high_price,
            high_date=item.high_date,
            current_price=item.current_price,
            drop_pct=item.drop_pct,
            total_mv=item.total_mv,
            circ_mv=item.circ_mv,
            drop_min=drop_min,
            drop_max=drop_max,
            all_high_points=json.dumps([h.model_dump() for h in item.all_high_points]),
        )
        session.add(result)

    await session.commit()


async def get_kline_with_highs(ts_code: str, date_start: str, date_end: str) -> dict:
    """获取K线数据 + 高点标记"""
    async with async_session() as session:
        result = await session.execute(
            select(DailyQuote)
            .where(and_(
                DailyQuote.ts_code == ts_code,
                DailyQuote.trade_date >= date_start,
                DailyQuote.trade_date <= date_end,
            ))
            .order_by(DailyQuote.trade_date)
        )
        quotes = result.scalars().all()

        if not quotes:
            return {"ts_code": ts_code, "name": "", "klines": [], "high_points": []}

        klines = [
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
            for q in quotes
        ]

        stock_result = await session.execute(
            select(Stock.name).where(Stock.ts_code == ts_code)
        )
        name = stock_result.scalar() or ts_code

        high_points = find_high_points(klines)

        return {
            "ts_code": ts_code,
            "name": name,
            "klines": klines,
            "high_points": [h.model_dump() for h in high_points],
        }
