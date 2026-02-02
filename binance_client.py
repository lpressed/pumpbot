## binance_client.py (full corrected version with algo orders support + retries for balance/positions)

import os
import math
from typing import List, Dict, Optional

from binance.client import Client
from binance.exceptions import BinanceAPIException, BinanceRequestException
from dotenv import load_dotenv

import pandas as pd
import numpy as np
import time

load_dotenv()


class BinanceFuturesClient:
    def __init__(self, testnet: bool = False):
        api_key = os.getenv("BINANCE_API_KEY")
        api_secret = os.getenv("BINANCE_API_SECRET")

        if not api_key or not api_secret:
            raise ValueError("BINANCE_API_KEY or BINANCE_API_SECRET not set in .env")

        self.client = Client(
            api_key=api_key,
            api_secret=api_secret,
            testnet=testnet,
            requests_params={"timeout": 30},  # Increased timeout
        )

        if not self.test_connection():
            raise ConnectionError("Не удалось подключиться к Binance Futures API")

    def get_position_mode(self) -> str:
        try:
            mode = self.client.futures_get_position_mode()
            return "HEDGE" if mode["dualSidePosition"] else "ONE_WAY"
        except Exception as e:
            print(f"[ERROR] get_position_mode: {e}")
            return "UNKNOWN"

    def test_connection(self) -> bool:
        try:
            resp = self.client.futures_ping()
            return resp == {}
        except Exception as e:
            print(f"[CONN ERROR] {e}")
            return False

    def get_balance_usdt(self) -> float:
        for attempt in range(3):
            try:
                account = self.client.futures_account()
                for asset in account["assets"]:
                    if asset["asset"] == "USDT":
                        return float(asset["walletBalance"])
                return 0.0
            except Exception as e:
                print(f"[RETRY BALANCE {attempt+1}/3] {e}")
                time.sleep(2)
        print("[FATAL BALANCE] Failed after 3 retries")
        return 0.0

    def get_open_positions(self) -> List[Dict]:
        for attempt in range(3):
            try:
                positions = self.client.futures_position_information()
                return [p for p in positions if float(p["positionAmt"]) != 0]
            except Exception as e:
                print(f"[RETRY POSITIONS {attempt+1}/3] {e}")
                time.sleep(2)
        print("[FATAL POSITIONS] Failed after 3 retries")
        return []

    def set_leverage(self, symbol: str, leverage: int) -> bool:
        try:
            self.client.futures_change_leverage(symbol=symbol, leverage=leverage)
            print(f"[OK] Leverage ×{leverage} set for {symbol}")
            return True
        except Exception as e:
            print(f"[ERROR] set_leverage {symbol}: {e}")
            return False

    def get_usdt_perpetual_symbols(self) -> List[str]:
        try:
            info = self.client.futures_exchange_info()
            return [
                s["symbol"]
                for s in info["symbols"]
                if s["contractType"] == "PERPETUAL"
                and s["quoteAsset"] == "USDT"
                and s["status"] == "TRADING"
            ]
        except Exception as e:
            print(f"[ERROR] get_symbols: {e}")
            return []

    def get_klines(self, symbol: str, interval: str, limit: int = 3) -> List:
        try:
            return self.client.futures_klines(symbol=symbol, interval=interval, limit=limit)
        except Exception as e:
            print(f"[ERROR] klines {symbol} {interval}: {e}")
            return []

    def get_current_price(self, symbol: str) -> float:
        try:
            ticker = self.client.futures_symbol_ticker(symbol=symbol)
            return float(ticker["price"])
        except Exception as e:
            print(f"[ERROR] price {symbol}: {e}")
            return 0.0

    def get_oi_growth(self, symbol: str, period: str = "5m", limit: int = 2) -> float:
        try:
            hist = self.client.futures_open_interest_hist(symbol=symbol, period=period, limit=limit)
            if len(hist) < 2:
                return 0.0
            prev = float(hist[-2]["sumOpenInterest"])
            curr = float(hist[-1]["sumOpenInterest"])
            return (curr - prev) / prev if prev > 0 else 0.0
        except Exception as e:
            print(f"[ERROR] OI growth {symbol}: {e}")
            return 0.0

    def get_qty_precision(self, symbol: str) -> int:
        try:
            info = self.client.futures_exchange_info()
            for s in info["symbols"]:
                if s["symbol"] == symbol:
                    for f in s["filters"]:
                        if f["filterType"] == "LOT_SIZE":
                            step = float(f["stepSize"])
                            return 0 if step >= 1 else int(-math.log10(step))
            return 3
        except Exception:
            return 3

    def get_price_precision(self, symbol: str) -> int:
        try:
            info = self.client.futures_exchange_info()
            for s in info["symbols"]:
                if s["symbol"] == symbol:
                    for f in s["filters"]:
                        if f["filterType"] == "PRICE_FILTER":
                            tick = float(f["tickSize"])
                            return 0 if tick >= 1 else int(-math.log10(tick))
            return 2
        except Exception:
            return 2

    def open_short_market(self, symbol: str, quantity: float) -> Optional[Dict]:
        try:
            qty = round(quantity, self.get_qty_precision(symbol))
            if qty <= 0:
                print(f"[ERROR] qty too small for {symbol}")
                return None

            params = {
                "symbol": symbol,
                "side": "SELL",
                "type": "MARKET",
                "quantity": qty,
            }

            mode = self.get_position_mode()
            if mode == "HEDGE":
                params["positionSide"] = "SHORT"

            order = self.client.futures_create_order(**params)
            print(f"[ENTRY OK] SHORT {symbol} | qty={qty} | id={order.get('orderId')}")
            return order
        except Exception as e:
            print(f"[ENTRY ERROR] {symbol}: {e}")
            return None

    def place_take_profit_market(
            self,
            symbol: str,
            quantity: float,
            stop_price: float,
            extra_params: dict = None
    ) -> Optional[Dict]:
        if extra_params is None:
            extra_params = {}

        try:
            stop_price_rounded = round(stop_price, self.get_price_precision(symbol))

            params = {
                "symbol": symbol,
                "side": "BUY",
                "type": "TAKE_PROFIT_MARKET",
                "stopPrice": stop_price_rounded,
                "closePosition": True,
                "timeInForce": "GTC",
                **extra_params
            }

            mode = self.get_position_mode()
            print(f"[TP DEBUG] Mode: {mode}")
            if mode == "HEDGE":
                params["positionSide"] = "SHORT"

            order = self.client.futures_create_order(**params)
            print(f"[TP OK] {symbol} TP @ {stop_price_rounded:.4f} | id={order.get('algoId')}")
            return order
        except Exception as e:
            print(f"[TP ERROR] {symbol}: {e}")
            return None

    def place_stop_loss_market(
            self,
            symbol: str,
            quantity: float,
            stop_price: float,
            extra_params: dict = None
    ) -> Optional[Dict]:
        if extra_params is None:
            extra_params = {}

        try:
            stop_price_rounded = round(stop_price, self.get_price_precision(symbol))

            params = {
                "symbol": symbol,
                "side": "BUY",
                "type": "STOP_MARKET",
                "stopPrice": stop_price_rounded,
                "closePosition": True,
                "timeInForce": "GTC",
                **extra_params
            }

            mode = self.get_position_mode()
            print(f"[SL DEBUG] Mode: {mode}")
            if mode == "HEDGE":
                params["positionSide"] = "SHORT"

            order = self.client.futures_create_order(**params)
            print(f"[SL OK] {symbol} SL @ {stop_price_rounded:.4f} | id={order.get('algoId')}")
            return order
        except Exception as e:
            print(f"[SL ERROR] {symbol}: {e}")
            return None

    def place_limit_sell(
            self,
            symbol: str,
            quantity: float,
            price: float
    ) -> Optional[Dict]:
        try:
            qty = round(quantity, self.get_qty_precision(symbol))
            price_rounded = round(price, self.get_price_precision(symbol))

            params = {
                "symbol": symbol,
                "side": "SELL",
                "type": "LIMIT",
                "quantity": qty,
                "price": price_rounded,
                "timeInForce": "GTC",
            }

            mode = self.get_position_mode()
            if mode == "HEDGE":
                params["positionSide"] = "SHORT"

            order = self.client.futures_create_order(**params)
            print(f"[LIMIT SELL OK] {symbol} @ {price_rounded:.4f} qty={qty} id={order.get('orderId')}")
            return order
        except Exception as e:
            print(f"[LIMIT SELL ERROR] {symbol}: {e}")
            return None

    def cancel_order(self, symbol: str, order_id: int) -> bool:
        try:
            self.client.futures_cancel_order(symbol=symbol, orderId=order_id)
            print(f"[CANCEL OK] order {order_id} for {symbol}")
            return True
        except Exception as e:
            if "Unknown order" in str(e) or "order does not exist" in str(e).lower():
                return True
            print(f"[CANCEL ERROR] {symbol} order {order_id}: {e}")
            return False

    def cancel_algo_order(self, symbol: str, algo_id: int) -> bool:
        try:
            self.client.futures_cancel_algo_order(symbol=symbol, algoId=algo_id)
            print(f"[CANCEL ALGO OK] algo {algo_id} for {symbol}")
            return True
        except Exception as e:
            if "not exist" in str(e).lower():
                return True
            print(f"[CANCEL ALGO ERROR] {symbol} algo {algo_id}: {e}")
            return False

    def get_open_tp_orders(self, symbol: str) -> list:
        try:
            orders = self.client.futures_get_open_algo_orders(symbol=symbol)
            tp_orders = [
                o for o in orders
                if o["orderType"] == "TAKE_PROFIT_MARKET"
                and o["side"] == "BUY"
                and o.get("positionSide") == "SHORT"
                and o["algoStatus"] == "NEW"
            ]
            print(f"[TP SCAN] Found {len(tp_orders)} TP orders for {symbol}")
            return tp_orders
        except Exception as e:
            print(f"[ERROR get_open_tp_orders] {symbol}: {e}")
            return []

    def get_open_sl_orders(self, symbol: str) -> list:
        try:
            orders = self.client.futures_get_open_algo_orders(symbol=symbol)
            sl_orders = [
                o for o in orders
                if o["orderType"] == "STOP_MARKET"
                and o["side"] == "BUY"
                and o.get("positionSide") == "SHORT"
                and o["algoStatus"] == "NEW"
            ]
            print(f"[SL SCAN] Found {len(sl_orders)} SL orders for {symbol}")
            return sl_orders
        except Exception as e:
            print(f"[ERROR get_open_sl_orders] {symbol}: {e}")
            return []

    def calculate_ema(self, klines: List, periods: List[int]) -> List[np.ndarray]:
        """Расчет EMA для нескольких периодов"""
        closes = pd.Series([float(k[4]) for k in klines])
        emas = []
        for p in periods:
            ema = closes.ewm(span=p, adjust=False).mean().values
            emas.append(ema)
        return emas

    def calculate_rsi(self, klines: List, period: int = 14) -> np.ndarray:
        """Расчет RSI"""
        closes = pd.Series([float(k[4]) for k in klines])
        delta = closes.diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
        rs = gain / loss
        rsi = 100 - (100 / (1 + rs))
        return rsi.values

    # ─── МЕТОДЫ ДЛЯ СПОТА И CONVERT ───────────────────────────────────────

    def get_spot_balance(self, asset='USDT') -> float:
        """Свободный баланс USDT на спотовом аккаунте"""
        try:
            account = self.client.get_account()
            for b in account['balances']:
                if b['asset'] == asset:
                    return float(b['free'])
            return 0.0
        except Exception as e:
            print(f"[ERROR] get_spot_balance {asset}: {e}")
            return 0.0

    def get_asset_balance_spot(self, asset: str) -> float:
        """Баланс конкретного ассета на споте (например BTC, ETH)"""
        try:
            account = self.client.get_account()
            for b in account['balances']:
                if b['asset'] == asset:
                    return float(b['free'])
            return 0.0
        except Exception as e:
            print(f"[ERROR] get_asset_balance_spot {asset}: {e}")
            return 0.0

    def transfer_futures_to_spot(self, amount: float, asset='USDT') -> bool:
        """Перевод с фьючерсов на спот"""
        try:
            self.client.futures_account_transfer(
                asset=asset,
                amount=amount,
                type=1  # 1 = futures → spot
            )
            print(f"[TRANSFER OK] {amount:.2f} {asset} → spot")
            return True
        except Exception as e:
            print(f"[TRANSFER ERROR] {amount:.2f} {asset}: {e}")
            return False

    def convert_request_quote(self, from_asset: str, to_asset: str, from_amount: float) -> Optional[Dict]:
        """Получить котировку для конвертации"""
        try:
            quote = self.client.convert_request_quote(
                fromAsset=from_asset,
                toAsset=to_asset,
                fromAmount=from_amount
            )
            return quote
        except Exception as e:
            print(f"[CONVERT QUOTE ERROR] {from_asset} → {to_asset}: {e}")
            return None

    def convert_trade(self, quote_id: str) -> bool:
        """Подтвердить конвертацию по quote"""
        try:
            self.client.convert_trade(quoteId=quote_id)
            print(f"[CONVERT TRADE OK] quote_id={quote_id}")
            return True
        except Exception as e:
            print(f"[CONVERT TRADE ERROR] quote_id={quote_id}: {e}")
            return False

    def get_price_spot(self, symbol: str) -> float:
        """Текущая цена для спотовой пары (альтернатива get_current_price)"""
        try:
            ticker = self.client.get_symbol_ticker(symbol=symbol)
            return float(ticker["price"])
        except Exception as e:
            print(f"[ERROR] get_price_spot {symbol}: {e}")
            return 0.0

    def get_futures_available_balance(self, asset='USDT') -> float:
        try:
            account = self.client.futures_account()
            for asset_info in account['assets']:
                if asset_info['asset'] == asset:
                    return float(asset_info['availableBalance'])
            return 0.0
        except Exception as e:
            print(f"[ERROR] get_futures_available_balance: {e}")
            return 0.0