# main.py
import time
from binance_client import BinanceFuturesClient
from config import *
from telegram_handler import TelegramHandler
from dotenv import load_dotenv
import os
import pandas as pd  # для EMA/MACD в фильтре

load_dotenv()

position_tracker = {}  # symbol: {'prev_qty': float, 'levels_done': int, 'initial_qty': float, 'opened': bool, 'sl_tp_checked': bool}


def main():
    print("=== PUMP → SHORT BOT (fixed TP/SL + limit averaging) ===")
    print(f"Mode: {TRADE_MODE} | Real: {REAL_ACCOUNT} | Lev: x{LEVERAGE}")
    print(f"Pos size: {POSITION_SIZE * 100}% | Max open: {MAX_OPEN_TRADES}")
    print(f"Pump ≥{PUMP_PERCENT}% | OI ≥{MIN_OI_GROWTH * 100}%")
    print(f"SL: {SL_PERCENT}% | TP: {TP_PERCENT}% | Interval: {CHECK_INTERVAL}s")
    if USE_AVERAGING and TRADE_MODE == "ADVANCED":
        print(f"Averaging: ON | Levels: {AVG_LEVELS} | Drop %: {AVG_DROP_PERCENT} | Multi: {AVG_MULTIPLIER}")

    try:
        client = BinanceFuturesClient(testnet=False)
    except Exception as e:
        print(f"[FATAL] Client init failed: {e}")
        return

    tg_handler = TelegramHandler(os.getenv("TG_TOKEN"), os.getenv("TG_CHAT_ID"))
    tg_handler.send_message("🚀 Бот запущен | Mode: " + TRADE_MODE)

    balance = client.get_balance_usdt()
    print(f"[INFO] USDT Balance: {balance:.2f}")
    tg_handler.send_message(f"💰 Баланс: {balance:.2f} USDT")

    if balance <= 0:
        print("[ERROR] Zero balance. Check keys / deposit.")
        tg_handler.send_message("❌ Нулевой баланс!")
        return

    symbols = client.get_usdt_perpetual_symbols()
    print(f"[INFO] {len(symbols)} USDT perpetual symbols loaded\n")
    tg_handler.send_message(f"📈 Загружено {len(symbols)} символов")

    while True:
        print(f"--- Scan {time.strftime('%H:%M:%S')} ---")

        balance = client.get_balance_usdt()
        open_pos = client.get_open_positions()
        print(f"Open positions: {len(open_pos)} / {MAX_OPEN_TRADES}")

        # =============================================================
        # УНИВЕРСАЛЬНАЯ ПРОВЕРКА SL/TP ДЛЯ ВСЕХ ШОРТ-ПОЗИЦИЙ
        # =============================================================
        for pos in open_pos:
            symbol = pos['symbol']
            current_amt = float(pos['positionAmt'])
            if current_amt >= 0:
                continue

            entry_price = float(pos['entryPrice'])
            total_qty = abs(current_amt)

            tracker = position_tracker.setdefault(symbol, {
                'prev_qty': 0,
                'levels_done': 0,
                'initial_qty': 0,
                'opened': False,
                'sl_tp_checked': False
            })

            if total_qty > 0 and not tracker['opened']:
                tracker['prev_qty'] = total_qty
                tracker['initial_qty'] = total_qty
                tracker['opened'] = True
                print(f"[INIT] {symbol} opened → qty {total_qty:.4f}, entry {entry_price:.4f}")

            if total_qty > 0 and not tracker['sl_tp_checked']:
                tp_orders = client.get_open_tp_orders(symbol)
                sl_orders = client.get_open_sl_orders(symbol)

                tp_exists = len(tp_orders) > 0
                sl_exists = len(sl_orders) > 0

                print(f"[CHECK SL/TP] {symbol}: TP={tp_exists}, SL={sl_exists}")

                if not sl_exists or not tp_exists:
                    sl_price = entry_price * (1 + SL_PERCENT / 100)
                    tp_price = entry_price * (1 - TP_PERCENT / 100)

                    print(f"[ADD SL/TP] {symbol} SL@{sl_price:.4f} TP@{tp_price:.4f}")

                    for o in tp_orders + sl_orders:
                        client.cancel_algo_order(symbol, o['algoId'])

                    sl_res = client.place_stop_loss_market(symbol, 0, sl_price)
                    tp_res = client.place_take_profit_market(symbol, 0, tp_price)

                    tg_handler.send_message(
                        f"🔧 Добавлены/обновлены SL/TP для {symbol}\n"
                        f"SL: {sl_price:.4f} ({'OK' if sl_res else 'FAIL'})\n"
                        f"TP: {tp_price:.4f} ({'OK' if tp_res else 'FAIL'})"
                    )

                tracker['sl_tp_checked'] = True

        # =============================================================
        # ПРОВЕРКА УСРЕДНЕНИЯ (только ADVANCED)
        # =============================================================
        if TRADE_MODE == "ADVANCED" and USE_AVERAGING:
            for pos in open_pos:
                symbol = pos['symbol']
                current_amt = float(pos['positionAmt'])
                if current_amt >= 0:
                    continue

                total_qty = abs(current_amt)
                entry_price = float(pos['entryPrice'])

                tracker = position_tracker[symbol]

                if tracker['opened'] and total_qty > tracker['prev_qty'] + 0.0001 and tracker[
                    'levels_done'] < AVG_LEVELS:
                    print(f"[AVG TRIGGERED] {symbol} | qty {tracker['prev_qty']:.4f} → {total_qty:.4f}")

                    tp_orders = client.get_open_tp_orders(symbol)
                    sl_orders = client.get_open_sl_orders(symbol)
                    for o in tp_orders + sl_orders:
                        client.cancel_algo_order(symbol, o['algoId'])

                    new_sl_price = entry_price * (1 + SL_PERCENT / 100)
                    new_tp_price = entry_price * (1 - TP_PERCENT / 100)

                    client.place_stop_loss_market(symbol, 0, new_sl_price)
                    client.place_take_profit_market(symbol, 0, new_tp_price)

                    tg_handler.send_message(
                        f"📈 Усреднение сработало {symbol}\n"
                        f"Новый объём: {total_qty:.4f}\n"
                        f"Новый SL: {new_sl_price:.4f}\n"
                        f"Новый TP: {new_tp_price:.4f}"
                    )

                    tracker['prev_qty'] = total_qty
                    tracker['levels_done'] += 1

        # =============================================================
        # НОВОЕ: АВТО-ПЕРЕВОД ПРИБЫЛИ + УМНАЯ ПОКУПКА НА СПОТЕ
        # =============================================================
        if AUTO_TRANSFER_ENABLED:
            current_f_bal = client.get_balance_usdt()
            available_bal = client.get_futures_available_balance()  # ИЗМЕНЕНО: проверяем реально доступный баланс

            if available_bal >= MIN_TRANSFER_AMOUNT + 0.1:  # запас на погрешности
                safe_minimum = max(MIN_FUTURES_SAFE_BALANCE, 0)
                profit_part = available_bal - safe_minimum
                if profit_part > 0:
                    transfer_amt = max(profit_part * TRANSFER_PCT_PROFIT, MIN_TRANSFER_AMOUNT)
                    transfer_amt = min(transfer_amt, available_bal - 0.1)  # оставляем запас

                    print(f"[TRANSFER ATTEMPT] Trying {transfer_amt:.2f} USDT (available: {available_bal:.2f})")
                    if client.transfer_futures_to_spot(transfer_amt):
                        tg_handler.send_message(
                            f"💸 Авто-перевод\n"
                            f"Сумма: {transfer_amt:.2f} USDT → спот\n"
                            f"Доступно на фьючерсах осталось: {available_bal - transfer_amt:.2f}"
                        )

                        # ─── УМНАЯ ПОКУПКА НА СПОТЕ ЧЕРЕЗ CONVERT ──────────────────────────────
                        if SPOT_AUTO_BUY_ENABLED:
                            spot_usdt = client.get_spot_balance('USDT')

                            if spot_usdt < MIN_SPOT_THRESHOLD:
                                tg_handler.send_message(
                                    f"📌 На споте USDT < {MIN_SPOT_THRESHOLD}$ — покупка не проводится"
                                )
                            else:
                                purchased_something = False
                                remaining_usdt = spot_usdt

                                for asset_info in SPOT_ASSETS:
                                    symbol = asset_info['symbol']
                                    to_asset = asset_info['to_asset']
                                    weight = asset_info['weight']

                                    desired_usdt = remaining_usdt * weight
                                    if desired_usdt < 0.01:
                                        continue

                                    asset_bal = client.get_asset_balance_spot(to_asset)
                                    price = client.get_price_spot(symbol)
                                    asset_usdt_equiv = asset_bal * price if price > 0 else 0

                                    if asset_usdt_equiv >= MIN_SPOT_THRESHOLD:
                                        print(f"[SKIP BUY] {to_asset} уже ≥ {MIN_SPOT_THRESHOLD}$")
                                        continue

                                    quote = client.convert_request_quote('USDT', to_asset, desired_usdt)
                                    if quote and 'quoteId' in quote:
                                        if client.convert_trade(quote['quoteId']):
                                            received = float(quote.get('toAmount', 0))
                                            tg_handler.send_message(
                                                f"🔄 Конвертация\n"
                                                f"{desired_usdt:.2f} USDT → {to_asset}\n"
                                                f"Получено ≈ {received:.8f} {to_asset}"
                                            )
                                            purchased_something = True
                                            remaining_usdt -= desired_usdt

                                if not purchased_something:
                                    tg_handler.send_message(
                                        f"📌 Все целевые активы уже ≥ {MIN_SPOT_THRESHOLD}$ — остаток в USDT"
                                    )
                    else:
                        tg_handler.send_message(f"❌ Перевод не удался (возможно заблокировано позициями)")
                else:
                    tg_handler.send_message(f"📌 Нет прибыли для перевода (available: {available_bal:.2f}$)")
            else:
                if available_bal > 0:
                    tg_handler.send_message(
                        f"📌 Доступно только {available_bal:.2f}$ для перевода\n"
                        f"(позиции/ордера блокируют средства — ждём закрытия)"
                    )

        # =============================================================
        # ОТКРЫТИЕ НОВЫХ ПОЗИЦИЙ
        # =============================================================
        if len(open_pos) < MAX_OPEN_TRADES:
            for symbol in symbols:
                if any(p["symbol"] == symbol and float(p["positionAmt"]) < 0 for p in open_pos):
                    continue

                pump_found = False
                growth = 0
                tf_used = ""
                for tf in TIMEFRAMES:
                    kl = client.get_klines(symbol, tf, limit=3)
                    if len(kl) < 3:
                        continue

                    close_old = float(kl[0][4])
                    close_now = float(kl[2][4])
                    growth = (close_now - close_old) / close_old if close_old > 0 else 0

                    if growth >= PUMP_PERCENT / 100:
                        print(f"[SIGNAL] {time.strftime('%H:%M:%S')} {symbol} @ {tf}: +{growth * 100:.2f}%")
                        pump_found = True
                        tf_used = tf
                        break

                if not pump_found:
                    continue


                price = client.get_current_price(symbol)
                if price <= 0:
                    print(f"[SKIP] {symbol} invalid price")
                    continue

                oi_growth = 0
                ema9 = None
                ema21 = None
                rsi_val = None

                signal_msg = f"📈 Сигнал: {symbol}\nЦена: {price:.4f}\nПамп: +{growth * 100:.2f}%\nTF: {tf_used}"

                oi_growth = client.get_oi_growth(symbol)
                print(f"[OI] {symbol}: {oi_growth * 100:.2f}%")
                signal_msg += f"\nOI: +{oi_growth * 100:.2f}%"

                kl_ind = client.get_klines(symbol, tf_used, limit=50)
                if len(kl_ind) >= 50:
                    emas = client.calculate_ema(kl_ind, periods=[9, 21])
                    ema9 = emas[0][-1]
                    ema21 = emas[1][-1]
                    signal_msg += f"\nEMA9: {ema9:.4f}\nEMA21: {ema21:.4f}"

                    rsi = client.calculate_rsi(kl_ind, period=14)
                    rsi_val = rsi[-1]
                    signal_msg += f"\nRSI: {rsi_val:.2f}"
                else:
                    signal_msg += "\n[Индикаторы недоступны — мало данных]"

                if TRADE_MODE == "ADVANCED":
                    if oi_growth < MIN_OI_GROWTH:
                        print(f"[FILTER] OI too low for {symbol}")
                        tg_handler.send_message(signal_msg + "\n🚫 OI слишком низкий")
                        continue

                    if ema9 <= ema21:
                        print(f"[FILTER] {symbol}: No EMA crossover")
                        tg_handler.send_message(signal_msg + "\n🚫 Нет EMA кроссовера")
                        continue

                    if rsi_val <= 70:
                        print(f"[FILTER] {symbol}: RSI {rsi_val:.2f} not overbought")
                        tg_handler.send_message(signal_msg + "\n🚫 RSI не >70")
                        continue

                    print(f"[ADV] {symbol}: EMA OK | RSI {rsi_val:.2f} OK")

                tg_handler.send_message(signal_msg)

                print(f"[TRADE] {symbol} → SHORT")
                tg_handler.send_message(f"💥 Трейд: {symbol} SHORT")

                if not client.set_leverage(symbol, LEVERAGE):
                    tg_handler.send_message(f"❌ Ошибка леверидж {symbol}")
                    continue

                risk_usdt = balance * POSITION_SIZE
                position_value = risk_usdt * LEVERAGE
                qty = position_value / price if price > 0 else 0
                print(
                    f"[QTY CALC] {symbol} balance={balance:.2f}, risk_usdt={risk_usdt:.2f}, value={position_value:.2f}, qty={qty:.4f}")

                if qty <= 0:
                    print(f"[SKIP] {symbol} qty={qty} <=0")
                    tg_handler.send_message(f"❌ Ошибка: Недопустимый qty для {symbol}")
                    continue

                qty_rounded = round(qty, client.get_qty_precision(symbol))
                print(f"[QTY ROUNDED] {symbol} qty_rounded={qty_rounded}")

                if qty_rounded <= 0:
                    print(f"[SKIP] {symbol} qty_rounded={qty_rounded} <=0")
                    continue

                sl_price = price * (1 + SL_PERCENT / 100)
                tp_price = price * (1 - TP_PERCENT / 100)

                if REAL_ACCOUNT:
                    entry_order = client.open_short_market(symbol, qty_rounded)
                    if not entry_order:
                        tg_handler.send_message(f"❌ Ошибка открытия SHORT {symbol}")
                        continue

                    client.place_stop_loss_market(symbol, 0, sl_price)
                    client.place_take_profit_market(symbol, 0, tp_price)

                    tp_orders = client.get_open_tp_orders(symbol)
                    sl_orders = client.get_open_sl_orders(symbol)

                    status = f"📉 Открыт SHORT {symbol} @ ~{price:.2f}\n"
                    status += f"SL: {sl_price:.4f} ({'OK' if len(sl_orders) > 0 else 'ОШИБКА'})\n"
                    status += f"TP: {tp_price:.4f} ({'OK' if len(tp_orders) > 0 else 'ОШИБКА'})"
                    tg_handler.send_message(status)

                    open_pos = client.get_open_positions()
                    print(f"[POST-OPEN CHECK] Теперь открытых позиций: {len(open_pos)}")
                    tg_handler.send_message(f"🔄 После открытия: открытых позиций {len(open_pos)} / {MAX_OPEN_TRADES}")

                else:
                    print(f"[TEST] SHORT {symbol} | qty ≈ {qty_rounded} @ ~{price:.2f}")
                    print(f"      SL @ {sl_price:.4f}  (+{SL_PERCENT}%)")
                    print(f"      TP @ {tp_price:.4f}  (-{TP_PERCENT}%)")
                    tg_handler.send_message(
                        f"🧪 Тест: SHORT {symbol} @ ~{price:.2f}\nSL: {sl_price:.4f}\nTP: {tp_price:.4f}")

                if TRADE_MODE == "ADVANCED" and USE_AVERAGING:
                    position_tracker[symbol] = {
                        'prev_qty': qty_rounded,
                        'levels_done': 0,
                        'initial_qty': qty_rounded,
                        'opened': True
                    }

                    initial_qty = qty_rounded
                    for level in range(1, AVG_LEVELS + 1):
                        avg_percent = level * AVG_DROP_PERCENT
                        avg_price = price * (1 + avg_percent / 100)
                        avg_qty = initial_qty * (AVG_MULTIPLIER ** (level - 1))
                        avg_qty_rounded = round(avg_qty, client.get_qty_precision(symbol))

                        if avg_qty_rounded > 0:
                            order = client.place_limit_sell(symbol, avg_qty_rounded, avg_price)
                            if order:
                                tg_handler.send_message(
                                    f"📌 Лимит усреднения {level}/{AVG_LEVELS} {symbol}\n"
                                    f"Цена: {avg_price:.4f} (+{avg_percent}%)\n"
                                    f"Qty: {avg_qty_rounded:.4f}"
                                )

        time.sleep(CHECK_INTERVAL)


if __name__ == "__main__":
    main()