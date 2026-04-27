"""行情抓取服务 - 同花顺问财统一数据源

数据源：同花顺问财 API（Iwencai）
- 全A股列表+实时行情+市值+行业板块：一次查询搞定（1000条/页）
- K线数据：逗号分隔批量查询（最多20只/批，250天日K线）
- 优势：一源替代三源（新浪+东财+NeoData），无限流之忧

统一流程 update_all_data():
  Phase 1: 问财API获取全市场股票列表+实时行情+市值+行业 → 保存 stocks + realtime_quotes
  Phase 2: 批量抓取250天K线数据（20只/批） → 保存 daily_quotes
"""
import asyncio
import json
import logging
import os
import re
import urllib.request
from datetime import datetime, time, timedelta
from typing import Optional

# 加载 .env 文件中的环境变量
from pathlib import Path
_env_file = Path(__file__).resolve().parent.parent.parent / ".env"
if _env_file.exists():
    for line in _env_file.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            key, value = key.strip(), value.strip()
            if key and key not in os.environ:
                os.environ[key] = value

from sqlalchemy import select, delete, update, text, func
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.database import async_session
from app.models.models import Stock, DailyQuote, RealtimeQuote, FetchStatus

logger = logging.getLogger(__name__)

# ===== 同花顺问财 API 配置 =====
IWENCAI_API_URL = "https://openapi.iwencai.com/v1/query2data"
IWENCAI_API_KEY = os.environ.get("IWENCAI_API_KEY", "")
KLINE_DAYS = 250          # 默认获取250天K线
KLINE_BATCH_SIZE = 20     # 每批K线查询的股票数（问财上限20只）
LIST_PAGE_SIZE = 1000     # 列表查询每页条数

# ===== 全局进度追踪 =====
_task_progress = {
    "task": "",
    "total": 0,
    "current": 0,
    "status": "idle",
    "message": "",
    "start_time": None,
    "phase": "",
}


def get_progress() -> dict:
    return _task_progress.copy()


def _set_progress(task: str, total: int, current: int, status: str, message: str = "", phase: str = ""):
    _task_progress.update({
        "task": task, "total": total, "current": current,
        "status": status, "message": message,
    })
    if phase:
        _task_progress["phase"] = phase


def _reset_progress():
    _task_progress.update({
        "task": "", "total": 0, "current": 0, "status": "idle",
        "message": "", "start_time": None, "phase": "",
    })


# ===== 同花顺问财 API 调用 =====

def _iwencai_query(query: str, page: int = 1, limit: int = 10) -> dict:
    """调用同花顺问财 API（同步）"""
    if not IWENCAI_API_KEY:
        raise ValueError("IWENCAI_API_KEY 环境变量未设置")

    payload = {
        "query": query,
        "page": str(page),
        "limit": str(limit),
        "is_cache": "1",
        "expand_index": "true",
    }
    headers = {
        "Authorization": f"Bearer {IWENCAI_API_KEY}",
        "Content-Type": "application/json",
    }

    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(IWENCAI_API_URL, data=data, headers=headers, method="POST")
    try:
        response = urllib.request.urlopen(req, timeout=60)
        result = json.loads(response.read().decode("utf-8"))
        status_code = result.get("status_code", 0)
        return {
            "success": status_code == 0,
            "code_count": result.get("code_count", 0),
            "datas": result.get("datas", []),
            "status_code": status_code,
            "status_msg": result.get("status_msg", ""),
        }
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")[:500]
        logger.error(f"问财API HTTP错误 {e.code}: {body}")
        return {"success": False, "code_count": 0, "datas": [], "status_code": e.code, "status_msg": body}
    except Exception as e:
        logger.error(f"问财API调用失败: {e}")
        return {"success": False, "code_count": 0, "datas": [], "status_code": -1, "status_msg": str(e)}


async def _iwencai_query_async(query: str, page: int = 1, limit: int = 10) -> dict:
    """异步调用问财API"""
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, _iwencai_query, query, page, limit)


# ===== 数据解析 =====

def _find_field(item: dict, prefix: str) -> any:
    """从问财返回的item中查找字段值（支持带日期后缀的键名）
    
    问财API返回格式：收盘价[20260427]=11.4
    优先匹配带日期后缀的键，回退到无后缀的键
    """
    # 先找所有匹配前缀的键（如"收盘价[20260427]"）
    candidates = []
    for key in item.keys():
        if key == prefix:
            candidates.append((0, key))  # 精确匹配优先级最高
        elif key.startswith(prefix + "[") and key.endswith("]"):
            candidates.append((1, key))  # 带日期后缀的

    if not candidates:
        return 0

    # 优先精确匹配，否则取最新的日期后缀
    candidates.sort(key=lambda x: (x[0], x[1]), reverse=False)
    if candidates[0][0] == 0:
        return item[candidates[0][1]]
    
    # 带日期后缀的取最新（日期后缀最大的）
    dated = [(k, item[k]) for _, k in candidates if _ != 0]
    if dated:
        dated.sort(key=lambda x: x[0], reverse=True)  # 按键名倒序（日期后缀大的在前）
        return dated[0][1]
    
    return item.get(prefix, 0)


def _parse_stock_list_item(item: dict) -> dict:
    """解析问财返回的股票列表项为统一格式
    
    问财API字段格式：收盘价[20260427]=11.4, 涨跌幅[20260427]=3.6, 总市值[20260427]=2.2e11
    非日期字段：股票代码, 股票简称, 所属同花顺行业
    """
    ts_code = item.get("股票代码", "")
    name = item.get("股票简称", "")

    if ts_code.endswith(".SH"):
        market = "sh"
    elif ts_code.endswith(".SZ"):
        market = "sz"
    elif ts_code.endswith(".BJ"):
        market = "bj"
    else:
        market = ""

    # 使用 _find_field 获取带日期后缀的字段值
    price = _find_field(item, "收盘价") or 0
    change_pct = _find_field(item, "涨跌幅") or 0
    total_mv_raw = _find_field(item, "总市值") or 0
    circ_mv_raw = _find_field(item, "流通市值") or _find_field(item, "a股流通市值") or 0
    open_price = _find_field(item, "开盘价") or 0
    high_price = _find_field(item, "最高价") or 0
    low_price = _find_field(item, "最低价") or 0
    volume = _find_field(item, "成交量") or 0
    amount = _find_field(item, "成交额") or 0
    turnover = _find_field(item, "换手率") or 0
    pe = _find_field(item, "市盈率(pe,ttm)") or _find_field(item, "动态市盈率") or 0
    pb = _find_field(item, "市净率") or 0

    # 昨收价反推
    pre_close = 0
    if price and change_pct:
        try:
            pre_close = round(price / (1 + change_pct / 100), 3)
        except:
            pass

    # 同花顺行业（3级列表）
    industry_list = item.get("所属同花顺行业", [])
    if isinstance(industry_list, list) and len(industry_list) >= 1:
        industry = industry_list[0]
        sector = industry_list[1] if len(industry_list) >= 2 else industry_list[0]
        sub_sector = industry_list[2] if len(industry_list) >= 3 else ""
    elif isinstance(industry_list, str) and industry_list:
        industry = industry_list
        sector = industry_list
        sub_sector = ""
    else:
        industry = ""
        sector = ""
        sub_sector = ""

    return {
        "ts_code": ts_code,
        "name": name,
        "market": market,
        "price": price,
        "change_pct": change_pct,
        "open": open_price,
        "high": high_price,
        "low": low_price,
        "pre_close": pre_close,
        "volume": volume,
        "amount": amount,
        "turnover": turnover,
        "total_mv": total_mv_raw / 1e8 if total_mv_raw else 0,  # 元→亿元
        "circ_mv": circ_mv_raw / 1e8 if circ_mv_raw else 0,
        "industry": industry,
        "sector": sector,
        "sub_sector": sub_sector,
        "pe": pe,
        "pb": pb,
        "pct_chg": change_pct,
    }


def _parse_kline_data(item: dict) -> list:
    """解析问财返回的K线横向数据为纵向列表"""
    if not item:
        return []

    date_pattern = re.compile(r'\[(\d{8})\]$')
    dates = set()
    for key in item.keys():
        m = date_pattern.search(key)
        if m:
            dates.add(m.group(1))

    if not dates:
        return []

    klines = []
    for date_str in dates:
        formatted = f"{date_str[:4]}-{date_str[4:6]}-{date_str[6:8]}"
        close_price = item.get(f"收盘价[{date_str}]", 0) or 0
        if close_price <= 0:
            continue
        klines.append({
            "date": formatted,
            "open": item.get(f"开盘价[{date_str}]", 0) or 0,
            "close": close_price,
            "high": item.get(f"最高价[{date_str}]", 0) or 0,
            "low": item.get(f"最低价[{date_str}]", 0) or 0,
            "volume": item.get(f"成交量[{date_str}]", 0) or 0,
            "amount": item.get(f"成交额[{date_str}]", 0) or 0,
            "turnover": item.get(f"换手率[{date_str}]", 0) or 0,
            "pct_chg": item.get(f"涨跌幅[{date_str}]", 0) or 0,
        })

    klines.sort(key=lambda x: x["date"])
    return klines


# ===== 统一数据更新入口 =====

async def update_all_data(days: int = KLINE_DAYS):
    """统一数据更新：同花顺问财一源搞定
    
    Phase 1: 获取全市场列表+实时行情+市值+行业
    Phase 2: 批量抓取250天K线数据（20只/批）
    """
    if _task_progress.get("status") == "running":
        logger.warning("已有任务在运行中，跳过")
        return

    if not IWENCAI_API_KEY:
        _set_progress("更新全量数据", 0, 0, "error", "未设置 IWENCAI_API_KEY 环境变量")
        return

    _reset_progress()
    _set_progress("更新全量数据", 0, 0, "running", "正在启动...", phase="init")
    _task_progress["start_time"] = datetime.now()

    try:
        # ============ Phase 1: 问财API获取全市场数据 ============
        _set_progress("更新全量数据", 0, 0, "running",
                     "Phase 1: 问财API获取全市场实时行情+行业+市值...", phase="realtime")

        all_stocks = []
        page = 1
        while True:
            result = await _iwencai_query_async(
                "全部A股 股票代码简称收盘价涨跌幅总市值 所属同花顺行业 换手率 开盘价最高价最低价 成交额成交量 动态市盈率市净率 a股流通市值",
                page=page, limit=LIST_PAGE_SIZE
            )
            if not result["success"]:
                if page == 1:
                    _set_progress("更新全量数据", 0, 0, "error",
                                 f"问财API调用失败: {result.get('status_msg', '未知错误')}")
                    return
                break

            datas = result["datas"]
            if not datas:
                break

            for item in datas:
                parsed = _parse_stock_list_item(item)
                if parsed["ts_code"]:  # 保留所有有代码的股票（价格可能为0表示停牌）
                    all_stocks.append(parsed)

            total_count = result["code_count"]
            _set_progress("更新全量数据", total_count, len(all_stocks), "running",
                         f"Phase 1: 第{page}页，已获取 {len(all_stocks)}/{total_count} 只",
                         phase="realtime")

            if len(all_stocks) >= total_count:
                break
            page += 1

        if not all_stocks:
            _set_progress("更新全量数据", 0, 0, "error", "未获取到任何股票数据")
            return

        total = len(all_stocks)
        logger.info(f"Phase 1: 获取到 {total} 只股票数据")

        # 保存到数据库
        _set_progress("更新全量数据", total, 0, "running",
                     f"Phase 1: 保存 {total} 只股票数据...", phase="realtime")

        async with async_session() as session:
            count = 0
            for stock_data in all_stocks:
                try:
                    # 保存/更新股票基本信息
                    stmt = sqlite_insert(Stock).values(
                        ts_code=stock_data["ts_code"],
                        name=stock_data["name"],
                        market=stock_data["market"],
                        secid="",
                        total_mv=stock_data.get("total_mv", 0),
                        circ_mv=stock_data.get("circ_mv", 0),
                        industry=stock_data.get("industry", ""),
                        sector=stock_data.get("sector", ""),
                        eastmoney_industry=stock_data.get("sub_sector", ""),
                    )
                    stmt = stmt.on_conflict_do_update(
                        index_elements=["ts_code"],
                        set_={
                            "name": stmt.excluded.name,
                            "market": stmt.excluded.market,
                            "total_mv": stmt.excluded.total_mv,
                            "circ_mv": stmt.excluded.circ_mv,
                            "industry": stmt.excluded.industry,
                            "sector": stmt.excluded.sector,
                            "eastmoney_industry": stmt.excluded.eastmoney_industry,
                        }
                    )
                    await session.execute(stmt)

                    # 保存/更新实时行情（包括停牌股票）
                    rt_stmt = sqlite_insert(RealtimeQuote).values(
                        ts_code=stock_data["ts_code"],
                        name=stock_data["name"],
                        price=stock_data.get("price", 0),
                        change_pct=stock_data.get("change_pct", 0),
                        open=stock_data.get("open", 0),
                        high=stock_data.get("high", 0),
                        low=stock_data.get("low", 0),
                        pre_close=stock_data.get("pre_close", 0),
                        volume=stock_data.get("volume", 0),
                        amount=stock_data.get("amount", 0),
                        turnover=stock_data.get("turnover", 0),
                        total_mv=stock_data.get("total_mv", 0),
                        circ_mv=stock_data.get("circ_mv", 0),
                    )
                    rt_stmt = rt_stmt.on_conflict_do_update(
                        index_elements=["ts_code"],
                        set_={
                            "name": rt_stmt.excluded.name,
                            "price": rt_stmt.excluded.price,
                            "change_pct": rt_stmt.excluded.change_pct,
                            "open": rt_stmt.excluded.open,
                            "high": rt_stmt.excluded.high,
                            "low": rt_stmt.excluded.low,
                            "pre_close": rt_stmt.excluded.pre_close,
                            "volume": rt_stmt.excluded.volume,
                            "amount": rt_stmt.excluded.amount,
                            "turnover": rt_stmt.excluded.turnover,
                            "total_mv": rt_stmt.excluded.total_mv,
                            "circ_mv": rt_stmt.excluded.circ_mv,
                        }
                    )
                    await session.execute(rt_stmt)

                    count += 1
                    if count % 500 == 0:
                        await session.commit()
                        _set_progress("更新全量数据", total, count, "running",
                                     f"Phase 1: 已保存 {count}/{total} 只", phase="realtime")

                except Exception as e:
                    logger.warning(f"保存 {stock_data.get('ts_code')} 失败: {e}")

            await session.commit()
            await _update_fetch_status(session)

        logger.info(f"Phase 1 完成：实时数据 {count} 只")
        _set_progress("更新全量数据", total, total, "running",
                     f"Phase 1 完成！{count} 只股票已保存，开始获取K线...", phase="kline")

        # ============ Phase 2: 批量抓取K线数据 ============
        ts_codes = [s["ts_code"] for s in all_stocks if s.get("ts_code")]
        kline_result = await _fetch_kline_batch(ts_codes, days)

        logger.info(f"Phase 2 完成：K线数据 {kline_result['success']}/{kline_result['total']} 只成功，{kline_result.get('skip', 0)} 跳过，{kline_result.get('error', 0)} 失败")

        _set_progress("更新全量数据", len(ts_codes), len(ts_codes), "completed",
                     f"全部完成！实时 {count} 只，K线 {kline_result['success']}/{kline_result['total']} 只成功")
        logger.info("全量数据更新完成")

    except Exception as e:
        _set_progress("更新全量数据", 0, 0, "error", f"更新失败: {str(e)}")
        logger.error(f"全量数据更新失败: {e}", exc_info=True)


async def _fetch_kline_batch(ts_codes: list, days: int = KLINE_DAYS) -> dict:
    """批量抓取K线数据（问财20只/批）"""
    total = len(ts_codes)
    _set_progress("更新全量数据", total, 0, "running",
                 f"Phase 2: 开始获取K线数据（{KLINE_BATCH_SIZE}只/批）...", phase="kline")

    success_count = 0
    skip_count = 0  # 问财未返回数据的股票（停牌/退牌等）
    error_count = 0  # API调用失败
    processed = 0
    total_batches = (total + KLINE_BATCH_SIZE - 1) // KLINE_BATCH_SIZE

    # 分批处理
    for i in range(0, total, KLINE_BATCH_SIZE):
        batch_codes = ts_codes[i:i + KLINE_BATCH_SIZE]
        batch_num = i // KLINE_BATCH_SIZE + 1

        try:
            # 构造逗号分隔的代码列表
            codes_str = ",".join(batch_codes)
            query = f"{codes_str} 近{days}个交易日日K线开盘价收盘价最高价最低价成交量成交额换手率涨跌幅"

            result = await _iwencai_query_async(query, page=1, limit=KLINE_BATCH_SIZE + 5)

            if not result["success"]:
                logger.warning(f"K线批次 {batch_num}/{total_batches} API失败: status={result.get('status_code')} msg={result.get('status_msg','')}")
            
            if result["success"] and result.get("datas"):
                batch_success = 0
                for item in result["datas"]:
                    code = item.get("股票代码", "")
                    klines = _parse_kline_data(item)
                    if klines:
                        try:
                            await _save_kline_data(code, klines)
                            batch_success += 1
                        except Exception as e:
                            logger.debug(f"保存K线 {code} 失败: {e}")
                            skip_count += 1
                    else:
                        skip_count += 1
                
                success_count += batch_success
                # 问财未返回的股票计为skip
                skip_count += len(batch_codes) - len(result["datas"])
            else:
                error_count += len(batch_codes)
                logger.warning(f"K线批次 {batch_num}/{total_batches} 失败: {result.get('status_msg', '无数据')}")

        except Exception as e:
            error_count += len(batch_codes)
            logger.warning(f"K线批次 {batch_num}/{total_batches} 异常: {e}")

        processed = min(i + KLINE_BATCH_SIZE, total)
        # 每批都更新进度
        _set_progress("更新全量数据", total, processed, "running",
                     f"Phase 2: K线 {processed}/{total}（成功{success_count} 跳过{skip_count} 失败{error_count}）",
                     phase="kline")

        # 每批之间稍作间隔，避免过于频繁
        await asyncio.sleep(0.3)

    return {"total": total, "success": success_count, "skip": skip_count, "error": error_count}


async def _save_kline_data(ts_code: str, klines: list):
    """保存K线数据到数据库（批量upsert）"""
    if not klines:
        return
    
    async with async_session() as session:
        for kline in klines:
            stmt = sqlite_insert(DailyQuote).values(
                ts_code=ts_code,
                trade_date=kline["date"],
                open=kline["open"],
                close=kline["close"],
                high=kline["high"],
                low=kline["low"],
                volume=kline["volume"],
                amount=kline["amount"],
                pct_chg=kline.get("pct_chg", 0),
                turnover=kline.get("turnover", 0),
            )
            stmt = stmt.on_conflict_do_update(
                index_elements=["ts_code", "trade_date"],
                set_={
                    "open": stmt.excluded.open,
                    "close": stmt.excluded.close,
                    "high": stmt.excluded.high,
                    "low": stmt.excluded.low,
                    "volume": stmt.excluded.volume,
                    "amount": stmt.excluded.amount,
                    "pct_chg": stmt.excluded.pct_chg,
                    "turnover": stmt.excluded.turnover,
                }
            )
            await session.execute(stmt)
        await session.commit()


# ===== 旧接口兼容 =====

async def update_all_realtime_data():
    """更新全部A股实时数据（旧接口，建议用 update_all_data 替代）"""
    await update_all_data()


async def fetch_kline_background():
    """后台抓取K线数据（旧接口）"""
    if _task_progress.get("status") == "running":
        logger.warning("已有任务在运行中，跳过K线抓取")
        return

    async with async_session() as session:
        result = await session.execute(select(Stock.ts_code))
        ts_codes = [r[0] for r in result.fetchall()]

    if ts_codes:
        _reset_progress()
        _set_progress("K线数据获取", 0, 0, "running", "开始获取K线数据...", phase="kline")
        await _fetch_kline_batch(ts_codes, KLINE_DAYS)


# ===== 获取单只股票实时行情（问财API） =====

async def _fetch_realtime_quote(ts_code: str) -> Optional[dict]:
    """获取实时行情 - 同花顺问财"""
    try:
        result = await _iwencai_query_async(
            f"{ts_code} 收盘价涨跌幅开盘价最高价最低价总市值流通市值换手率",
            page=1, limit=5
        )
        if result["success"] and result["datas"]:
            item = result["datas"][0]
            parsed = _parse_stock_list_item(item)
            if parsed["price"] > 0:
                return parsed
    except Exception as e:
        logger.debug(f"问财获取 {ts_code} 实时行情失败: {e}")
    return None


async def _fetch_kline(ts_code: str, start_date: str = "19700101",
                       end_date: str = "20500101", limit: int = 0):
    """获取K线数据 - 同花顺问财"""
    days = limit if limit > 0 else KLINE_DAYS
    try:
        result = await _iwencai_query_async(
            f"{ts_code} 近{days}个交易日日K线开盘价收盘价最高价最低价成交量成交额换手率涨跌幅",
            page=1, limit=5
        )
        if result["success"] and result["datas"]:
            klines = _parse_kline_data(result["datas"][0])
            if klines and len(klines) > 3:
                return klines
    except Exception as e:
        logger.debug(f"问财获取 {ts_code} K线失败: {e}")
    return []


async def _fetch_stock_info(ts_code: str) -> Optional[dict]:
    """获取股票行业板块信息 - 同花顺问财"""
    try:
        result = await _iwencai_query_async(
            f"{ts_code} 所属同花顺行业",
            page=1, limit=5
        )
        if result["success"] and result["datas"]:
            item = result["datas"][0]
            industry_list = item.get("所属同花顺行业", [])
            if isinstance(industry_list, list) and len(industry_list) >= 1:
                return {
                    "industry": industry_list[0],
                    "sector": industry_list[1] if len(industry_list) >= 2 else industry_list[0],
                    "eastmoney_industry": industry_list[2] if len(industry_list) >= 3 else "",
                }
            elif isinstance(industry_list, str) and industry_list:
                return {"industry": industry_list, "sector": industry_list, "eastmoney_industry": ""}
    except Exception as e:
        logger.debug(f"问财获取 {ts_code} 行业信息失败: {e}")
    return None


# ===== 其他辅助函数 =====

async def init_stock_list():
    """初始化股票列表 - 使用问财API"""
    logger.info("开始初始化股票列表（使用问财API）...")
    await update_all_data()


async def fetch_and_save_realtime():
    """抓取全市场实时行情并保存"""
    await update_all_data()


async def fetch_and_save_daily(ts_code: str, days: int = 250):
    """抓取单只股票日K线并保存"""
    klines = await _fetch_kline(ts_code, limit=days)
    if klines:
        await _save_kline_data(ts_code, klines)


async def fetch_and_save_daily_batch(ts_codes: list, days: int = 250):
    """批量抓取日K线"""
    await _fetch_kline_batch(ts_codes, days)


async def update_stock_info_batch():
    """批量更新股票行业/板块信息"""
    async with async_session() as session:
        result = await session.execute(
            select(Stock.ts_code).where(Stock.industry.is_(None)).limit(500)
        )
        ts_codes = [r[0] for r in result.fetchall()]

    if ts_codes:
        _reset_progress()
        _set_progress("行业信息更新", len(ts_codes), 0, "running", "开始更新行业信息...", phase="industry")
        updated = 0
        for ts_code in ts_codes:
            info = await _fetch_stock_info(ts_code)
            if info and info.get("industry"):
                async with async_session() as session:
                    await session.execute(
                        update(Stock).where(Stock.ts_code == ts_code).values(
                            industry=info.get("industry", ""),
                            eastmoney_industry=info.get("eastmoney_industry", ""),
                            sector=info.get("sector", ""),
                        )
                    )
                    await session.commit()
                updated += 1
            await asyncio.sleep(0.3)
        _set_progress("行业信息更新", len(ts_codes), len(ts_codes), "completed",
                     f"行业信息更新完成：{updated}/{len(ts_codes)}")


async def update_market_cap_batch():
    """批量更新市值数据 - 问财已在Phase 1同步获取"""
    logger.info("市值数据已在全量更新时同步获取，如需更新请执行「更新全部数据」")


async def _update_industry_batch(ts_codes: list):
    """批量更新行业信息（兼容旧接口，问财已在Phase 1同步获取）"""
    logger.info("行业信息已在全量更新时同步获取")


async def _update_fetch_status(session):
    """更新抓取状态"""
    now = datetime.now()
    result = await session.execute(select(FetchStatus))
    status = result.scalar_one_or_none()

    if status:
        status.last_fetch_time = now
        status.fetch_count = (status.fetch_count or 0) + 1
    else:
        status = FetchStatus(is_running=1, last_fetch_time=now, fetch_count=1)
        session.add(status)

    await session.commit()


async def get_fetch_status() -> dict:
    """获取当前抓取状态"""
    async with async_session() as session:
        result = await session.execute(select(FetchStatus))
        status = result.scalar_one_or_none()

        if status:
            return {
                "is_running": bool(status.is_running),
                "last_fetch_time": status.last_fetch_time,
                "fetch_count": status.fetch_count or 0,
            }
        return {"is_running": False, "last_fetch_time": None, "fetch_count": 0}


async def set_fetch_running(running: bool):
    """设置抓取状态"""
    async with async_session() as session:
        result = await session.execute(select(FetchStatus))
        status = result.scalar_one_or_none()

        if status:
            status.is_running = 1 if running else 0
        else:
            status = FetchStatus(is_running=1 if running else 0, fetch_count=0)
            session.add(status)

        await session.commit()
