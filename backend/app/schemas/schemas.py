"""Pydantic数据模型"""
from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime


# ===== 股票基本信息 =====
class StockInfo(BaseModel):
    ts_code: str
    name: str
    market: str
    industry: Optional[str] = None
    eastmoney_industry: Optional[str] = None
    sector: Optional[str] = None
    total_mv: Optional[float] = None
    circ_mv: Optional[float] = None


# ===== 实时行情 =====
class RealtimeQuoteItem(BaseModel):
    ts_code: str
    name: str
    price: Optional[float] = None
    change_pct: Optional[float] = None
    open: Optional[float] = None
    high: Optional[float] = None
    low: Optional[float] = None
    pre_close: Optional[float] = None
    volume: Optional[float] = None
    amount: Optional[float] = None
    turnover: Optional[float] = None
    total_mv: Optional[float] = None
    circ_mv: Optional[float] = None
    industry: Optional[str] = None
    sector: Optional[str] = None
    updated_at: Optional[datetime] = None


class RealtimeQuoteResponse(BaseModel):
    total: int
    page: int
    page_size: int
    items: List[RealtimeQuoteItem]


# ===== 高点回落分析 =====
class DropAnalysisRequest(BaseModel):
    date_start: Optional[str] = None  # 默认半年前
    date_end: Optional[str] = None    # 默认今天
    drop_min: Optional[float] = 28.0   # 最小跌幅(%)，默认28%
    drop_max: Optional[float] = 38.0   # 最大跌幅(%)，默认38%
    min_market_cap: Optional[float] = 0  # 最小市值(亿)


class HighPoint(BaseModel):
    date: str
    price: float


class DropAnalysisItem(BaseModel):
    ts_code: str
    name: str
    industry: Optional[str] = None
    sector: Optional[str] = None
    high_price: float
    high_date: str
    current_price: float
    drop_pct: float
    total_mv: Optional[float] = None
    circ_mv: Optional[float] = None
    all_high_points: List[HighPoint] = []


class DropAnalysisResponse(BaseModel):
    total: int
    date_start: str
    date_end: str
    drop_min: float
    drop_max: float
    items: List[DropAnalysisItem]


# ===== K线数据 =====
class KlineItem(BaseModel):
    date: str
    open: float
    close: float
    high: float
    low: float
    volume: float
    amount: float
    pct_chg: Optional[float] = None
    turnover: Optional[float] = None


class KlineResponse(BaseModel):
    ts_code: str
    name: str
    klines: List[KlineItem]
    high_points: List[HighPoint]


# ===== 抓取状态 =====
class FetchStatusResponse(BaseModel):
    is_running: bool
    last_fetch_time: Optional[datetime] = None
    fetch_count: int = 0


class FetchToggleRequest(BaseModel):
    enable: bool


# ===== 搜索 =====
class SearchItem(BaseModel):
    ts_code: str
    name: str
    market: str
    industry: Optional[str] = None


class SearchResponse(BaseModel):
    items: List[SearchItem]
