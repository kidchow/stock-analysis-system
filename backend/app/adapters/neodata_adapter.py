"""NeoData数据适配层 - 使用腾讯云NeoData API获取金融数据"""
import asyncio
import json
import logging
import os
import re
from pathlib import Path
from typing import Optional, List, Dict

import requests

logger = logging.getLogger(__name__)

# NeoData配置
NEODATA_ENDPOINT = "https://copilot.tencent.com/agenttool/v1/neodata"
TOKEN_FILE = Path.home() / ".workbuddy" / ".neodata_token"


def _read_token() -> Optional[str]:
    """读取缓存的NeoData token"""
    try:
        token = TOKEN_FILE.read_text().strip()
        return token if token else None
    except (FileNotFoundError, PermissionError):
        return None


def _query_neodata(query: str, data_type: str = "api") -> dict:
    """调用NeoData API查询金融数据"""
    token = _read_token()
    if not token:
        raise Exception("NeoData token未配置，请先运行 connect_cloud_service 获取token")

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {token}",
    }
    payload = {
        "query": query,
        "channel": "neodata",
        "sub_channel": "workbuddy",
    }
    if data_type != "all":
        payload["data_type"] = data_type

    try:
        resp = requests.post(NEODATA_ENDPOINT, headers=headers, json=payload, timeout=30)
        resp.raise_for_status()
        result = resp.json()

        if result.get("code") == "40101" or resp.status_code in (401, 403):
            raise Exception("NeoData token已过期，需重新获取")

        return result
    except requests.RequestException as e:
        logger.error(f"NeoData请求失败: {e}")
        raise Exception(f"NeoData请求失败: {e}")


async def _async_query(query: str, data_type: str = "api") -> dict:
    """异步版本的NeoData查询"""
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, _query_neodata, query, data_type)


def _parse_number(text: str) -> float:
    """解析带逗号的数字，如 1,447.30 -> 1447.30"""
    if not text:
        return 0.0
    text = text.replace(",", "").replace("，", "").strip()
    try:
        return float(text)
    except ValueError:
        return 0.0


def _parse_realtime_content(content: str, ts_code: str) -> Optional[Dict]:
    """从NeoData实时行情文本中解析结构化数据"""
    try:
        result = {
            "ts_code": ts_code,
            "name": "",
            "price": 0,
            "change_pct": 0,
            "open": 0,
            "high": 0,
            "low": 0,
            "pre_close": 0,
            "volume": 0,
            "amount": 0,
            "turnover": 0,
            "total_mv": 0,
            "circ_mv": 0,
            "pe_ttm": 0,
        }

        # 解析股票名称: "贵州茅台(代码:600519.SH)"
        m = re.search(r"^([^\(（]+?)[\(（]代码", content, re.MULTILINE)
        if m:
            result["name"] = m.group(1).strip()

        # 解析数值字段 - 支持多种格式
        patterns = {
            "price": [r"最新价格[：:]\s*([\d,\.]+)\s*元"],
            "pre_close": [r"昨日收盘价格[：:]\s*([\d,\.]+)\s*元"],
            "open": [r"今日开盘价格[：:]\s*([\d,\.]+)\s*元"],
            "high": [r"最高价[：:]\s*([\d,\.]+)\s*元"],
            "low": [r"最低价[：:]\s*([\d,\.]+)\s*元"],
            "change_pct": [
                r"当日涨跌幅[：:]\s*([-\d,\.]+)%",           # 当日涨跌幅:1.95%
                r"当日涨跌幅[（(]%[）)][：:]\s*([-\d,\.]+)",   # 当日涨跌幅(%):1.95
            ],
            "turnover": [
                r"换手率[：:]\s*([\d,\.]+)%",                 # 换手率:0.33%
                r"换手率[（(]%[）)][：:]\s*([\d,\.]+)",        # 换手率(%):0.33
            ],
            "volume": [r"成交数量[（(]手[）)][：:]\s*([\d,]+)"],
            "amount": [r"成交金额[（(]万元[）)][：:]\s*([\d,\.]+)"],
            "total_mv": [r"总市值[（(]亿元[）)][：:]\s*([\d,\.]+)"],
            "circ_mv": [r"流通市值[（(]亿元[）)][：:]\s*([\d,\.]+)"],
            "pe_ttm": [r"市盈率[（(]TTM[）)][：:]\s*([\d,\.]+)"],
        }

        for field, pattern_list in patterns.items():
            for pattern in pattern_list:
                m = re.search(pattern, content)
                if m:
                    result[field] = _parse_number(m.group(1))
                    break

        # change_pct: NeoData返回百分比值(1.95表示1.95%)，转为小数(0.0195)
        result["change_pct"] = result.get("change_pct", 0) / 100

        # amount 是万元，需要转换为元
        result["amount"] = result.get("amount", 0) * 10000

        return result
    except Exception as e:
        logger.error(f"解析实时行情失败: {e}")
        return None


def _parse_kline_content(content: str) -> List[Dict]:
    """从NeoData历史行情文本中解析K线数据"""
    klines = []
    try:
        # 匹配格式: 2026-04-24：开盘价(元)：1,413.10;收盘价或最新价格(元)：1,447.08;...
        pattern = r"(\d{4}-\d{2}-\d{2})[：:]\s*开盘价[（(]元[）)][：:]\s*([\d,\.]+);?\s*收盘价或最新价格[（(]元[）)][：:]\s*([\d,\.]+);?\s*单日涨跌幅[（(]%[）)][：:]\s*([-\d,\.]+);?\s*成交量[（(]股[）)][：:]\s*([\d,]+);?\s*成交额[（(]元[）)][：:]\s*([\d,]+);?\s*最高价[（(]元[）)][：:]\s*([\d,\.]+);?\s*最低价[（(]元[）)][：:]\s*([\d,\.]+);?\s*换手率[（(]%[）)][：:]\s*([\d,\.]+)"

        for m in re.finditer(pattern, content):
            try:
                klines.append({
                    "date": m.group(1),
                    "open": _parse_number(m.group(2)),
                    "close": _parse_number(m.group(3)),
                    "pct_chg": _parse_number(m.group(4)),
                    "volume": _parse_number(m.group(5)) / 100,  # 股->手
                    "amount": _parse_number(m.group(6)),
                    "high": _parse_number(m.group(7)),
                    "low": _parse_number(m.group(8)),
                    "turnover": _parse_number(m.group(9)),
                })
            except (ValueError, IndexError):
                continue

    except Exception as e:
        logger.error(f"解析K线数据失败: {e}")

    return klines


def _parse_industry_content(content: str, ts_code: str) -> Optional[Dict]:
    """从NeoData行业信息文本中解析行业板块数据"""
    try:
        result = {
            "ts_code": ts_code,
            "name": "",
            "industry": "",
            "eastmoney_industry": "",
            "sector": "",
        }

        # 匹配股票名称
        m = re.search(r"(\S+?)（股票代码[：:]", content)
        if m:
            result["name"] = m.group(1).replace("公司", "")

        # 匹配一级行业
        m = re.search(r"所属一级行业[：:]\s*(\S+?)[，,；;\n]", content)
        if m:
            result["industry"] = m.group(1).strip()

        # 匹配二级行业（作为东财行业分类）
        m = re.search(r"所属二级行业[：:]\s*(\S+?)[；;，,\n]", content)
        if m:
            result["eastmoney_industry"] = m.group(1).strip()

        # 所属板块 - 使用一级行业作为板块
        if result["industry"]:
            result["sector"] = result["industry"]

        # 从板块信息中提取
        m = re.search(r"该股票所属的(\S+?)板块涨跌幅", content)
        if m:
            result["sector"] = m.group(1).strip()

        return result
    except Exception as e:
        logger.error(f"解析行业信息失败: {e}")
        return None


async def fetch_realtime_quote(ts_code: str) -> Optional[Dict]:
    """获取单只股票实时行情"""
    # 从ts_code解析股票名称关键词
    code = ts_code.split(".")[0]

    try:
        data = await _async_query(f"{ts_code}最新股价")
        api_recalls = data.get("data", {}).get("apiData", {}).get("apiRecall", [])

        for recall in api_recalls:
            if recall.get("type") in ("股票实时行情", "basic_info"):
                content = recall.get("content", "")
                if content:
                    parsed = _parse_realtime_content(content, ts_code)
                    if parsed and parsed.get("price", 0) > 0:
                        return parsed

        logger.warning(f"NeoData未返回 {ts_code} 的实时行情")
        return None
    except Exception as e:
        logger.error(f"NeoData获取 {ts_code} 实时行情失败: {e}")
        return None


async def fetch_kline(ts_code: str, start_date: str = "19700101",
                      end_date: str = "20500101", limit: int = 0) -> List[Dict]:
    """获取日K线数据"""
    try:
        # 计算天数区间
        days_map = {0: "", 30: "1个月", 90: "3个月", 180: "半年", 250: "1年", 500: "2年"}
        period = days_map.get(limit, f"{limit}天")

        query = f"{ts_code}近{period}的日K线数据" if period else f"{ts_code}历史行情数据"
        data = await _async_query(query)

        api_recalls = data.get("data", {}).get("apiData", {}).get("apiRecall", [])

        for recall in api_recalls:
            if recall.get("type") in ("股票历史走势", "basic_info"):
                content = recall.get("content", "")
                if content:
                    klines = _parse_kline_content(content)
                    if klines:
                        # 过滤日期范围
                        start = start_date.replace("-", "")
                        end = end_date.replace("-", "")
                        filtered = []
                        for k in klines:
                            d = k["date"].replace("-", "")
                            if start <= d <= end:
                                filtered.append(k)
                        if limit > 0:
                            filtered = filtered[-limit:]
                        return filtered

        logger.warning(f"NeoData未返回 {ts_code} 的K线数据")
        return []
    except Exception as e:
        logger.error(f"NeoData获取 {ts_code} K线数据失败: {e}")
        return []


async def fetch_stock_info(ts_code: str) -> Optional[Dict]:
    """获取股票行业板块信息"""
    try:
        data = await _async_query(f"{ts_code}所属行业和板块")
        api_recalls = data.get("data", {}).get("apiData", {}).get("apiRecall", [])

        for recall in api_recalls:
            content = recall.get("content", "")
            if content and ("行业" in content or "板块" in content):
                parsed = _parse_industry_content(content, ts_code)
                if parsed:
                    return parsed

        # 尝试从实时行情中提取板块信息
        data = await _async_query(f"{ts_code}最新股价")
        api_recalls = data.get("data", {}).get("apiData", {}).get("apiRecall", [])

        for recall in api_recalls:
            if recall.get("type") == "股票实时行情":
                content = recall.get("content", "")
                if content:
                    parsed = _parse_industry_content(content, ts_code)
                    if parsed:
                        return parsed

        logger.warning(f"NeoData未返回 {ts_code} 的行业信息")
        return None
    except Exception as e:
        logger.error(f"NeoData获取 {ts_code} 行业信息失败: {e}")
        return None


async def fetch_stock_list() -> List[Dict]:
    """获取A股股票列表 - NeoData不支持批量列表，返回None以使用fallback"""
    # NeoData不支持获取全市场股票列表
    # 返回None，让调用方使用fallback_stocks
    return None


async def fetch_batch_realtime(ts_codes: List[str], interval: float = 0.5) -> List[Dict]:
    """批量获取实时行情"""
    results = []
    for ts_code in ts_codes:
        try:
            quote = await fetch_realtime_quote(ts_code)
            if quote:
                results.append(quote)
            await asyncio.sleep(interval)  # 避免请求过快
        except Exception as e:
            logger.warning(f"批量获取 {ts_code} 失败: {e}")
    return results
