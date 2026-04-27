"""新浪财经API适配层 - 获取全A股列表和实时行情

API特点：
- 支持分页获取全部A股（沪深北），每页最多100条
- 一次请求返回股票列表+实时行情+市值数据
- 返回数据包含：价格、涨跌幅、成交量、市值等
- 比东方财富clist API更稳定，无SSL问题
"""
import asyncio
import json
import logging
import subprocess
from typing import List, Dict, Optional

logger = logging.getLogger(__name__)

SINA_API = "https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/Market_Center.getHQNodeData"

# 节点类型
NODES = {
    "sh_a": "沪A",   # 上海主板 + 科创板
    "sz_a": "深A",   # 深圳主板 + 创业板
    "bj_a": "京A",   # 北交所
}


def _curl_get(url: str, timeout: int = 15) -> Optional[dict]:
    """使用curl发起GET请求"""
    try:
        cmd = ["curl", "-s", "-m", str(timeout), url]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 5)
        if result.returncode == 0 and result.stdout.strip():
            return json.loads(result.stdout.strip())
    except Exception as e:
        logger.warning(f"curl请求失败: {e}")
    return None


async def _async_curl_get(url: str) -> Optional[dict]:
    """异步版本的curl请求"""
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, _curl_get, url)


def _parse_stock(item: dict) -> Dict:
    """解析单只股票数据，统一为系统内部格式
    
    Sina字段映射：
    - symbol: sh600519 (带市场前缀)
    - code: 600519
    - name: 贵州茅台
    - trade: 当前价
    - pricechange: 涨跌额
    - changepercent: 涨跌幅%
    - open/high/low: 开高低
    - settlement: 昨收
    - volume: 成交量(手)
    - amount: 成交额(元)
    - mktcap: 总市值(万元)
    - nmc: 流通市值(万元)
    - turnoverratio: 换手率%
    - per: 市盈率
    - pb: 市净率
    """
    symbol = item.get("symbol", "")
    code = item.get("code", "")
    name = item.get("name", "")
    
    # 解析市场
    if symbol.startswith("sh"):
        market = "sh"
    elif symbol.startswith("sz"):
        market = "sz"
    elif symbol.startswith("bj"):
        market = "bj"
    else:
        market = "sh"
    
    ts_code = f"{code}.{market.upper()}"
    
    # 安全转换数字
    def _safe_float(v, default=0.0):
        if v is None or v == "" or v == "-":
            return default
        try:
            return float(v)
        except (ValueError, TypeError):
            return default
    
    price = _safe_float(item.get("trade", 0))
    pre_close = _safe_float(item.get("settlement", 0))
    change_pct = _safe_float(item.get("changepercent", 0))
    mktcap_wan = _safe_float(item.get("mktcap", 0))  # 万元
    nmc_wan = _safe_float(item.get("nmc", 0))  # 万元
    
    return {
        "ts_code": ts_code,
        "code": code,
        "name": name,
        "market": market,
        "secid": f"{'1' if market == 'sh' else '0'}.{code}",
        # 实时行情
        "price": round(price, 2),
        "change_pct": round(change_pct / 100, 4),  # 转为小数，如 -3.186 -> -0.03186
        "open": round(_safe_float(item.get("open", 0)), 2),
        "high": round(_safe_float(item.get("high", 0)), 2),
        "low": round(_safe_float(item.get("low", 0)), 2),
        "pre_close": round(pre_close, 2),
        "volume": _safe_float(item.get("volume", 0)),  # 手
        "amount": _safe_float(item.get("amount", 0)),  # 元
        "turnover": round(_safe_float(item.get("turnoverratio", 0)) / 100, 4),  # 换手率，转为小数
        "total_mv": round(mktcap_wan / 10000, 2),  # 万元 -> 亿元
        "circ_mv": round(nmc_wan / 10000, 2),  # 万元 -> 亿元
        "pe": _safe_float(item.get("per", 0)),
        "pb": _safe_float(item.get("pb", 0)),
    }


async def fetch_page(node: str, page: int, num: int = 80) -> List[Dict]:
    """获取单页股票数据"""
    url = f"{SINA_API}?page={page}&num={num}&sort=symbol&asc=1&node={node}"
    data = await _async_curl_get(url)
    if not data or not isinstance(data, list):
        return []
    return [_parse_stock(item) for item in data]


async def fetch_all_astocks(progress_callback=None) -> List[Dict]:
    """获取全部A股股票列表+实时行情
    
    Args:
        progress_callback: 可选的进度回调函数 callback(node, page, total_pages, count)
    
    Returns:
        全部A股股票列表，含实时行情数据
    """
    all_stocks = []
    
    for node, node_name in NODES.items():
        page = 1
        while True:
            stocks = await fetch_page(node, page, num=80)
            if not stocks:
                break
            
            all_stocks.extend(stocks)
            logger.info(f"获取{node_name}第{page}页: {len(stocks)}只，累计{len(all_stocks)}只")
            
            if progress_callback:
                progress_callback(node_name, page, len(stocks), len(all_stocks))
            
            # 如果返回不满80条，说明是最后一页
            if len(stocks) < 80:
                break
            
            page += 1
            await asyncio.sleep(0.3)  # 请求间隔
    
    logger.info(f"共获取 {len(all_stocks)} 只A股")
    return all_stocks
