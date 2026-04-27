"""股票基本信息模型"""
from sqlalchemy import Column, String, Float, DateTime, Integer, UniqueConstraint
from sqlalchemy.sql import func
from app.database import Base


class Stock(Base):
    __tablename__ = "stocks"

    ts_code = Column(String(10), primary_key=True, comment="股票代码 如600519.SH")
    name = Column(String(20), nullable=False, comment="股票简称")
    market = Column(String(4), nullable=False, comment="市场 sh/sz/bj")
    secid = Column(String(10), comment="东方财富secid 如1.600519")
    industry = Column(String(50), comment="同花顺一级行业")
    eastmoney_industry = Column(String(50), comment="同花顺三级行业(细分)")
    sector = Column(String(50), comment="同花顺二级行业")
    total_mv = Column(Float, default=0, comment="总市值(亿元)")
    circ_mv = Column(Float, default=0, comment="流通市值(亿元)")
    year_high = Column(Float, default=0, comment="年内最高价")
    year_low = Column(Float, default=0, comment="年内最低价")
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class DailyQuote(Base):
    __tablename__ = "daily_quotes"

    id = Column(Integer, primary_key=True, autoincrement=True)
    ts_code = Column(String(10), nullable=False, index=True, comment="股票代码")
    trade_date = Column(String(10), nullable=False, comment="交易日期 YYYY-MM-DD")
    open = Column(Float, comment="开盘价")
    close = Column(Float, comment="收盘价")
    high = Column(Float, comment="最高价")
    low = Column(Float, comment="最低价")
    volume = Column(Float, comment="成交量(手)")
    amount = Column(Float, comment="成交额(元)")
    pct_chg = Column(Float, comment="涨跌幅%")
    turnover = Column(Float, comment="换手率%")

    __table_args__ = (
        # 联合唯一索引 - 确保同一股票同一天只有一条记录
        UniqueConstraint("ts_code", "trade_date", name="uq_stock_date"),
        {"sqlite_autoincrement": True},
    )


class RealtimeQuote(Base):
    __tablename__ = "realtime_quotes"

    ts_code = Column(String(10), primary_key=True, comment="股票代码")
    name = Column(String(20), comment="股票简称")
    price = Column(Float, comment="最新价")
    change_pct = Column(Float, comment="涨跌幅%")
    open = Column(Float, comment="开盘价")
    high = Column(Float, comment="最高价")
    low = Column(Float, comment="最低价")
    pre_close = Column(Float, comment="昨收价")
    volume = Column(Float, comment="成交量(手)")
    amount = Column(Float, comment="成交额(元)")
    turnover = Column(Float, comment="换手率%")
    total_mv = Column(Float, comment="总市值(亿)")
    circ_mv = Column(Float, comment="流通市值(亿)")
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class AnalysisResult(Base):
    __tablename__ = "analysis_results"

    id = Column(Integer, primary_key=True, autoincrement=True)
    ts_code = Column(String(10), nullable=False, index=True, comment="股票代码")
    name = Column(String(20), comment="股票简称")
    industry = Column(String(50), comment="行业")
    sector = Column(String(50), comment="板块")
    analysis_date = Column(String(10), comment="分析日期")
    date_start = Column(String(10), comment="区间开始")
    date_end = Column(String(10), comment="区间结束")
    high_price = Column(Float, comment="区间最高价")
    high_date = Column(String(10), comment="最高价日期")
    current_price = Column(Float, comment="当前价")
    drop_pct = Column(Float, comment="跌幅%")
    total_mv = Column(Float, comment="总市值(亿)")
    circ_mv = Column(Float, comment="流通市值(亿)")
    drop_min = Column(Float, default=0, comment="筛选最小跌幅%")
    drop_max = Column(Float, default=0, comment="筛选最大跌幅%(0=不限)")
    all_high_points = Column(String, comment="所有高点JSON")
    created_at = Column(DateTime, server_default=func.now())


class FetchStatus(Base):
    __tablename__ = "fetch_status"

    id = Column(Integer, primary_key=True, autoincrement=True)
    is_running = Column(Integer, default=0, comment="1=运行中 0=已暂停")
    last_fetch_time = Column(DateTime, comment="最后抓取时间")
    fetch_count = Column(Integer, default=0, comment="累计抓取次数")
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
