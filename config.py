# ===== РЕЖИМЫ =====
TRADE_MODE = "PUMP_ONLY"     # только шорты   режимы: PUMP_ONLY или ADVANCED
REAL_ACCOUNT = True          # False or True

# ===== РИСК-МЕНЕДЖМЕНТ =====
LEVERAGE = 10
POSITION_SIZE = 0.02         # 3% от депозита на каждую сделку/усреднение
MAX_OPEN_TRADES = 4

# ===== УСРЕДНЕНИЕ (вместо SL) =====
USE_AVERAGING = True
AVG_LEVELS = 2                 # сколько уровней усреднения
AVG_DROP_PERCENT = 10.0        # шаг в процентах (10%, 20% и т.д.)
AVG_MULTIPLIER = 2             # 1-й = ×1, 2-й = ×2, 3-й = ×4 и т.д. (если multiplier=2)

# ===== TAKE PROFIT =====
SL_PERCENT = 30
TP_PERCENT = 5.0

# ===== СКАНЕР =====
PUMP_PERCENT = 6.0
TIMEFRAMES = ["1m", "3m", "5m", "15m"]
MIN_OI_GROWTH = 0.03

# ===== СИСТЕМА =====
CHECK_INTERVAL = 300

# ===== АВТО-ПЕРЕВОД И СПOT =====
AUTO_TRANSFER_ENABLED          = True
TRANSFER_PCT_PROFIT            = 0.5
MIN_FUTURES_SAFE_BALANCE       = 30.0
MIN_TRANSFER_AMOUNT            = 1.0

SPOT_AUTO_BUY_ENABLED          = True
MIN_SPOT_THRESHOLD             = 5.0       # мин. эквивалент в USDT для skip
SPOT_ASSETS = [
    # Топ-3 (самые надёжные, большой вес)
    {'symbol': 'BTCUSDT',  'to_asset': 'BTC',  'weight': 0.25},
    {'symbol': 'ETHUSDT',  'to_asset': 'ETH',  'weight': 0.20},
    {'symbol': 'BNBUSDT',  'to_asset': 'BNB',  'weight': 0.10},     # экосистема Binance, скидки на комиссии

    # Средний слой (Layer1 и инфраструктура)
    {'symbol': 'SOLUSDT',  'to_asset': 'SOL',  'weight': 0.08},
    {'symbol': 'ADAUSDT',  'to_asset': 'ADA',  'weight': 0.06},
    {'symbol': 'AVAXUSDT', 'to_asset': 'AVAX', 'weight': 0.06},
    {'symbol': 'DOTUSDT',  'to_asset': 'DOT',  'weight': 0.05},

    # DeFi / Utility
    {'symbol': 'LINKUSDT', 'to_asset': 'LINK', 'weight': 0.05},
    {'symbol': 'UNIUSDT',  'to_asset': 'UNI',  'weight': 0.04},

    # AI / Emerging
    {'symbol': 'FETUSDT',  'to_asset': 'FET',  'weight': 0.04},    # Fetch.ai → AI-тема
    {'symbol': 'RNDRUSDT', 'to_asset': 'RNDR', 'weight': 0.04},    # Render → GPU/AI

    # Мем / высокорисковые, но популярные
    {'symbol': 'DOGEUSDT', 'to_asset': 'DOGE', 'weight': 0.03},
    {'symbol': 'SHIBUSDT', 'to_asset': 'SHIB', 'weight': 0.02},

    # Опционально: стейблкоины (если хочешь добавить безопасность)
    # {'symbol': 'USDCUSDT', 'to_asset': 'USDC', 'weight': 0.03},
]

# ===== ФИЛЬТР АПТРЕНДА ===== (остаётся как есть)
UPTREND_FILTER                 = True

