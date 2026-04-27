"""东方财富API适配层 - 使用curl请求（绕过Python SSL兼容性问题）

关键发现：push2/push2his API需要 ut 参数才能正常返回数据
- ut=fa5fd1943c7b386f172d6893dbfba10b 是通用token
- 股票列表API(clist)仍被封禁，需用fallback_stocks替代
"""
import asyncio
import json
import logging
import subprocess
from typing import Optional, List, Dict, Tuple

from app.config import (
    EASTMONEY_BASE, EASTMONEY_PUSH2, EASTMONEY_F10,
    REQUEST_INTERVAL, REQUEST_TIMEOUT, MAX_RETRY
)

logger = logging.getLogger(__name__)

# 东方财富通用ut token - 必须加此参数才能获取数据
EM_UT = "fa5fd1943c7b386f172d6893dbfba10b"

# 请求头
DESKTOP_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Referer": "https://quote.eastmoney.com/concept/sz300750.html",
}

LIST_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Referer": "https://quote.eastmoney.com/center/gridlist.html",
}


def _get_secid(code: str, market: str) -> str:
    """构建东方财富secid: 沪市1.xxx 深市0.xxx"""
    prefix = "1" if market == "sh" else "0"
    return f"{prefix}.{code}"


def _parse_ts_code(ts_code: str) -> Tuple[str, str]:
    """从ts_code(600519.SH)解析出code和market"""
    parts = ts_code.split(".")
    return parts[0], parts[1].lower()


def _curl_get(url: str, params: dict = None, headers: dict = None, timeout: int = 15) -> dict:
    """使用curl发起GET请求，绕过Python SSL问题
    
    注意：东方财富API对请求频率敏感，某些endpoint会间歇性返回空响应
    - push2（实时行情）：稳定可用
    - push2his（K线数据）：不稳定，可能被限流
    - 不加自定义headers反而更稳定
    """
    # 确保ut参数存在
    if params is None:
        params = {}
    if "ut" not in params:
        params["ut"] = EM_UT

    # 构建完整URL
    if params:
        query = "&".join(f"{k}={v}" for k, v in params.items())
        full_url = f"{url}?{query}"
    else:
        full_url = url

    for attempt in range(MAX_RETRY):
        try:
            # 第一次尝试：带headers
            cmd = ["curl", "-s", "-m", str(timeout)]
            if headers:
                for k, v in headers.items():
                    cmd.extend(["-H", f"{k}: {v}"])
            cmd.append(full_url)

            result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 5)
            if result.returncode == 0 and result.stdout.strip():
                try:
                    data = json.loads(result.stdout.strip())
                    if data:
                        return data
                except json.JSONDecodeError:
                    pass

            # 第二次尝试：不带headers（某些API不加headers反而能工作）
            if attempt == 0 and headers:
                cmd2 = ["curl", "-s", "-m", str(timeout), full_url]
                result2 = subprocess.run(cmd2, capture_output=True, text=True, timeout=timeout + 5)
                if result2.returncode == 0 and result2.stdout.strip():
                    try:
                        data2 = json.loads(result2.stdout.strip())
                        if data2:
                            return data2
                    except json.JSONDecodeError:
                        pass

            import time
            time.sleep(1)  # 重试间隔

        except Exception as e:
            logger.warning(f"curl请求失败(第{attempt + 1}次): {e}")
    raise Exception(f"curl请求最终失败: {url}")


async def _async_curl_get(url: str, params: dict = None, headers: dict = None) -> dict:
    """异步版本的curl请求"""
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, _curl_get, url, params, headers)


async def fetch_stock_list() -> List[Dict]:
    """获取全部A股股票列表 - 注意：此API可能被封禁，建议使用fallback"""
    all_stocks = []

    market_configs = [
        ("m:0+t:6,m:0+t:80", "sz"),
        ("m:1+t:2,m:1+t:23", "sh"),
    ]

    for fs, market in market_configs:
        page = 1
        while True:
            url = f"{EASTMONEY_PUSH2}/api/qt/clist/get"
            params = {
                "pn": page,
                "pz": 5000,
                "po": 1,
                "np": 1,
                "fltt": 2,
                "invt": 2,
                "fid": "f3",
                "fs": fs,
                "fields": "f12,f14",
            }
            try:
                data = await _async_curl_get(url, params, LIST_HEADERS)

                if data.get("data") and data["data"].get("diff"):
                    items = data["data"]["diff"]
                    for item in items:
                        code = item.get("f12", "")
                        name = item.get("f14", "")
                        if code and name:
                            all_stocks.append({
                                "code": code,
                                "name": name,
                                "market": market,
                                "ts_code": f"{code}.{market.upper()}",
                                "secid": _get_secid(code, market),
                            })
                    total = data["data"].get("total", 0)
                    if page * 5000 >= total:
                        break
                    page += 1
                    await asyncio.sleep(1)
                else:
                    break
            except Exception as e:
                logger.error(f"获取股票列表失败({market}): {e}")
                break

    logger.info(f"获取到 {len(all_stocks)} 只A股")
    return all_stocks


async def fetch_kline(ts_code: str, start_date: str = "19700101",
                      end_date: str = "20500101", limit: int = 0) -> List[Dict]:
    """获取日K线数据"""
    code, market = _parse_ts_code(ts_code)
    secid = _get_secid(code, market)

    url = f"{EASTMONEY_BASE}/api/qt/stock/kline/get"
    params = {
        "secid": secid,
        "fields1": "f1,f2,f3,f4,f5,f6",
        "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61",
        "klt": 101,
        "fqt": 1,
        "beg": start_date.replace("-", ""),
        "end": end_date.replace("-", ""),
    }
    if limit > 0:
        params["lmt"] = limit

    try:
        data = await _async_curl_get(url, params, DESKTOP_HEADERS)
    except Exception as e:
        logger.warning(f"获取 {ts_code} K线失败: {e}")
        return []

    klines = []
    if data.get("data") and data["data"].get("klines"):
        for line in data["data"]["klines"]:
            parts = line.split(",")
            if len(parts) >= 11:
                klines.append({
                    "date": parts[0],
                    "open": float(parts[1]),
                    "close": float(parts[2]),
                    "high": float(parts[3]),
                    "low": float(parts[4]),
                    "volume": float(parts[5]),
                    "amount": float(parts[6]),
                    "pct_chg": float(parts[8]),
                    "turnover": float(parts[10]),
                })

    return klines


async def fetch_realtime_quote(ts_code: str) -> Optional[Dict]:
    """获取单只股票实时行情"""
    code, market = _parse_ts_code(ts_code)
    secid = _get_secid(code, market)

    url = f"{EASTMONEY_PUSH2}/api/qt/stock/get"
    params = {
        "secid": secid,
        "fields": "f43,f44,f45,f46,f47,f48,f50,f51,f52,f55,f57,f58,f60,f84,f85,f116,f117,f162,f167,f168,f169,f170,f171",
    }

    try:
        data = await _async_curl_get(url, params, DESKTOP_HEADERS)
    except Exception as e:
        logger.warning(f"获取 {ts_code} 实时行情失败: {e}")
        return None

    if not data.get("data"):
        return None

    d = data["data"]

    def _safe_float(v, default=0.0):
        if v is None or v == "-" or v == "":
            return default
        return float(v)

    def _parse_price(v):
        val = _safe_float(v)
        # push2返回的价格，大于50000时需要除以100
        if val > 50000:
            return val / 100
        return val

    pre_close = _parse_price(d.get("f60", 0))
    price = _parse_price(d.get("f43", 0))
    change_pct = _safe_float(d.get("f170", 0)) / 100

    result = {
        "ts_code": ts_code,
        "name": d.get("f58", ""),
        "price": round(price, 2),
        "change_pct": change_pct,
        "open": round(_parse_price(d.get("f46", 0)), 2),
        "high": round(_parse_price(d.get("f44", 0)), 2),
        "low": round(_parse_price(d.get("f45", 0)), 2),
        "pre_close": round(pre_close, 2),
        "volume": _safe_float(d.get("f47", 0)),
        "amount": _safe_float(d.get("f48", 0)),
        "turnover": _safe_float(d.get("f168", 0)) / 100,
        "total_mv": round(_safe_float(d.get("f116", 0)) / 1e8, 2),
        "circ_mv": round(_safe_float(d.get("f117", 0)) / 1e8, 2),
    }
    return result


async def fetch_batch_realtime(ts_codes: List[str]) -> List[Dict]:
    """批量获取实时行情"""
    results = []
    for ts_code in ts_codes:
        try:
            quote = await fetch_realtime_quote(ts_code)
            if quote:
                results.append(quote)
        except Exception as e:
            logger.warning(f"获取 {ts_code} 实时行情失败: {e}")
    return results


async def fetch_stock_info(ts_code: str) -> Optional[Dict]:
    """获取股票F10信息：行业、板块、公司概况"""
    code, market = _parse_ts_code(ts_code)

    url = f"{EASTMONEY_F10}/PC_HSF10/CompanySurvey/PageAjax"
    params = {"code": f"{market}{code}"}

    try:
        data = await _async_curl_get(url, params, DESKTOP_HEADERS)
        jbzl = data.get("jbzl", [])
        if jbzl:
            info = jbzl[0]
            return {
                "ts_code": ts_code,
                "name": info.get("SECURITY_NAME_ABBR", ""),
                "industry": info.get("INDUSTRYCSRC1", ""),
                "eastmoney_industry": info.get("EM2016", ""),
                "sector": info.get("SECURITY_TYPE", ""),
            }
    except Exception as e:
        logger.warning(f"获取 {ts_code} F10信息失败: {e}")

    return None


async def fetch_stock_info_batch(ts_codes: List[str], batch_size: int = 10) -> List[Dict]:
    """批量获取股票F10信息"""
    results = []
    for i in range(0, len(ts_codes), batch_size):
        batch = ts_codes[i:i + batch_size]
        for ts_code in batch:
            info = await fetch_stock_info(ts_code)
            if info:
                results.append(info)
        if i + batch_size < len(ts_codes):
            await asyncio.sleep(1)
    return results
