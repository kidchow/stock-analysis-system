"""配置文件"""
import os

# 数据库
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
os.makedirs(DATA_DIR, exist_ok=True)
DATABASE_URL = f"sqlite+aiosqlite:///{os.path.join(DATA_DIR, 'stock.db')}"

# 东方财富API
EASTMONEY_BASE = "https://push2his.eastmoney.com"
EASTMONEY_PUSH2 = "https://push2.eastmoney.com"
EASTMONEY_F10 = "https://emweb.securities.eastmoney.com"

# 请求控制
REQUEST_INTERVAL = 0.25  # 每次请求间隔(秒)
REQUEST_TIMEOUT = 15     # 请求超时(秒)
MAX_RETRY = 3            # 最大重试次数

# 行情抓取
FETCH_INTERVAL_SECONDS = 30  # 盘中抓取间隔(秒)
MARKET_OPEN_HOUR = 9
MARKET_OPEN_MINUTE = 30
MARKET_CLOSE_HOUR = 15
MARKET_CLOSE_MINUTE = 0

# 分析默认参数
DEFAULT_DATE_RANGE_DAYS = 180  # 默认半年
DEFAULT_DROP_MIN = 28.0        # 默认最小跌幅28%
DEFAULT_DROP_MAX = 38.0        # 默认最大跌幅38%
DEFAULT_DROP_THRESHOLD = 28.0  # 兼容旧字段

# 分页
PAGE_SIZE = 50
