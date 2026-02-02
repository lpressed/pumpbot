import telebot
from telebot.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton
import os
from dotenv import load_dotenv


load_dotenv()

BOT_TOKEN = os.getenv("TG_TOKEN")
TG_CHAT_ID = os.getenv("TG_CHAT_ID")

if not BOT_TOKEN or not TG_CHAT_ID:
    raise ValueError("TG_TOKEN или TG_CHAT_ID отсутствуют в .env")

bot = telebot.TeleBot(BOT_TOKEN)

# Словарь: ключ конфига → русское название кнопки
PARAM_LABELS = {
    "LEVERAGE":         "Плечо",
    "POSITION_SIZE":    "Размер позиции %",
    "MAX_OPEN_TRADES":  "Макс. открытых сделок",
    "USE_AVERAGING":    "Усреднение вкл/выкл",
    "AVG_LEVELS":       "Кол-во уровней усреднения",
    "AVG_DROP_PERCENT": "Просадка для усреднения %",
    "AVG_MULTIPLIER":   "Множитель усреднения",
    "SL_PERCENT":       "Стоп-лосс %",
    "TP_PERCENT":       "Тейк-профит %",
    "PUMP_PERCENT":     "Памп %",
    "MIN_OI_GROWTH":    "Мин. рост OI",
    "CHECK_INTERVAL":   "Интервал проверки (сек)",
}

EDITABLE_PARAMS = list(PARAM_LABELS.keys())

def read_config():
    config = {}
    try:
        with open("config.py", "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    k = k.strip()
                    v = v.strip().strip('"').strip("'")
                    try:
                        config[k] = eval(v)
                    except:
                        config[k] = v
    except Exception as e:
        print("Ошибка чтения config.py:", e)
    return config

def write_config(config):
    try:
        with open("config.py", "w", encoding="utf-8") as f:
            f.write("# ===== РЕЖИМЫ =====\n")
            f.write(f'TRADE_MODE = "{config.get("TRADE_MODE", "PUMP_ONLY")}"     # только шорты\n')
            f.write(f'REAL_ACCOUNT = {config.get("REAL_ACCOUNT", True)}\n\n')

            f.write("# ===== РИСК-МЕНЕДЖМЕНТ =====\n")
            f.write(f'LEVERAGE = {config.get("LEVERAGE", 10)}\n')
            f.write(f'POSITION_SIZE = {config.get("POSITION_SIZE", 0.57)}         # 3% от депозита на каждую сделку/усреднение\n')
            f.write(f'MAX_OPEN_TRADES = {config.get("MAX_OPEN_TRADES", 2)}\n\n')

            f.write("# ===== УСРЕДНЕНИЕ (вместо SL) =====\n")
            f.write(f'USE_AVERAGING = {config.get("USE_AVERAGING", True)}\n')
            f.write(f'AVG_LEVELS = {config.get("AVG_LEVELS", 2)}                 # сколько уровней усреднения (1 = без усреднения)\n')
            f.write(f'AVG_DROP_PERCENT = {config.get("AVG_DROP_PERCENT", 5.0)}         # цена должна вырасти на 5% для следующего уровня\n')
            f.write(f'AVG_MULTIPLIER = {config.get("AVG_MULTIPLIER", 1.0)}           # множитель размера следующей позиции (1.0 = такой же)\n\n')

            f.write("# ===== TAKE PROFIT =====\n")
            f.write(f'SL_PERCENT = {config.get("SL_PERCENT", 30)}               # стоп-лосс 1.3% (можно 1.0–1.5)\n')
            f.write(f'TP_PERCENT = {config.get("TP_PERCENT", 5.0)}               # тейк-профит от средней цены входа\n\n')

            f.write("# ===== СКАНЕР =====\n")
            f.write(f'PUMP_PERCENT = {config.get("PUMP_PERCENT", 1)}\n')
            f.write('TIMEFRAMES = ["1m", "3m", "5m", "15m"]\n')
            f.write(f'MIN_OI_GROWTH = {config.get("MIN_OI_GROWTH", 0.03)}\n\n')

            f.write("# ===== СИСТЕМА =====\n")
            f.write(f'CHECK_INTERVAL = {config.get("CHECK_INTERVAL", 60)}\n')

        print("config.py успешно перезаписан")
        return True
    except Exception as e:
        print("Ошибка записи config.py:", e)
        return False

def create_main_keyboard():
    kb = ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    kb.add(KeyboardButton("Режим"))
    kb.add(KeyboardButton("Конфиг"))
    kb.add(KeyboardButton("Текущий конфиг"))
    kb.add(KeyboardButton("Позиции"))
    return kb

@bot.message_handler(commands=['start'])
def cmd_start(message):
    bot.send_message(
        message.chat.id,
        "Управление ботом запущено\nВыберите действие:",
        reply_markup=create_main_keyboard()
    )

@bot.message_handler(func=lambda m: m.text == "Режим")
def mode_menu(message):
    markup = InlineKeyboardMarkup(row_width=1)
    markup.add(InlineKeyboardButton("Только пампы (PUMP_ONLY)", callback_data="mode_PUMP_ONLY"))
    markup.add(InlineKeyboardButton("Расширенный (ADVANCED)", callback_data="mode_ADVANCED"))
    bot.send_message(message.chat.id, "Выберите режим:", reply_markup=markup)

@bot.message_handler(func=lambda m: m.text == "Конфиг")
def config_menu(message):
    markup = InlineKeyboardMarkup(row_width=2)
    for key in EDITABLE_PARAMS:
        label = PARAM_LABELS.get(key, key)
        markup.add(InlineKeyboardButton(label, callback_data=f"edit_{key}"))
    bot.send_message(message.chat.id, "Что меняем?", reply_markup=markup)

@bot.message_handler(func=lambda m: m.text == "Текущий конфиг")
def show_current_config(message):
    cfg = read_config()
    lines = []
    for k in ["TRADE_MODE", "REAL_ACCOUNT"] + EDITABLE_PARAMS:
        val = cfg.get(k, "—")
        label = PARAM_LABELS.get(k, k)
        lines.append(f"{label:25} : {val}")
    text = "Текущие настройки:\n\n" + "\n".join(lines)
    bot.send_message(message.chat.id, text, reply_markup=create_main_keyboard())

@bot.message_handler(func=lambda m: m.text == "Позиции")
def show_positions(message):
    try:
        from binance_client import BinanceFuturesClient
        client = BinanceFuturesClient(testnet=False)
        positions = client.get_open_positions()

        if not positions:
            bot.send_message(message.chat.id, "Нет открытых позиций.", reply_markup=create_main_keyboard())
            return

        lines = ["Открытые позиции:\n"]
        for pos in positions:
            symbol = pos.get("symbol", "?")
            amt = float(pos.get("positionAmt", 0))
            if amt == 0: continue

            side = "LONG" if amt > 0 else "SHORT"
            entry = float(pos.get("entryPrice", 0))
            mark = float(pos.get("markPrice", 0))
            pnl = float(pos.get("unRealizedProfit", 0))

            lines.append(f"• {symbol} {side}")
            lines.append(f"  Кол-во: {abs(amt):.3f}")
            lines.append(f"  Вход:   {entry:.4f}")
            lines.append(f"  Текущ.: {mark:.4f}")
            lines.append(f"  PNL:    {pnl:+.2f} USDT")
            lines.append("")

        text = "\n".join(lines).strip()
        bot.send_message(message.chat.id, text or "Позиций нет", reply_markup=create_main_keyboard())

    except Exception as e:
        bot.send_message(message.chat.id, f"Ошибка получения позиций:\n{str(e)}", reply_markup=create_main_keyboard())

@bot.callback_query_handler(func=lambda call: True)
def handle_callback(call):
    print(f"[CALLBACK] Пользователь {call.from_user.id} нажал: {call.data}")
    bot.answer_callback_query(call.id)

    if call.data.startswith("mode_"):
        mode = call.data.split("_", 1)[1]
        print(f"[DEBUG] Меняем режим на {mode}")
        cfg = read_config()
        cfg["TRADE_MODE"] = mode
        if write_config(cfg):
            try:
                bot.edit_message_text(
                    f"Режим изменён → {mode}",
                    call.message.chat.id,
                    call.message.message_id
                )
            except Exception as e:
                print(f"[WARN] edit_message_text failed: {e}")
                bot.send_message(
                    call.message.chat.id,
                    f"Режим изменён → {mode}"
                )
        else:
            bot.send_message(call.message.chat.id, "Не удалось сохранить config.py")
        return

    if call.data.startswith("edit_"):
        key = call.data[5:]
        print(f"[DEBUG] Запрос на редактирование: {key}")
        if key not in EDITABLE_PARAMS:
            bot.send_message(call.message.chat.id, "Параметр не найден", reply_markup=create_main_keyboard())
            return

        cfg = read_config()
        current = cfg.get(key, "—")
        label = PARAM_LABELS.get(key, key)

        hint = "Новое значение:\n"
        if key == "USE_AVERAGING":
            hint += "(да / нет / true / false / 1 / 0)"
        elif key in ["LEVERAGE", "AVG_LEVELS", "MAX_OPEN_TRADES", "CHECK_INTERVAL"]:
            hint += "(целое число)"
        else:
            hint += "(число, можно точку)"

        msg = bot.send_message(
            call.message.chat.id,
            f"**{label}** сейчас = {current}\n\n{hint}",
            parse_mode="Markdown",
            reply_markup=telebot.types.ForceReply(selective=True)
        )

        bot.register_next_step_handler(msg, process_edit_value, key)



def process_edit_value(message, key):
    if not message.text:
        bot.reply_to(message, "Пустой ввод", reply_markup=create_main_keyboard())
        return

    text = message.text.strip()
    value = None

    try:
        if key == "USE_AVERAGING":
            low = text.lower()
            if low in ("true", "да", "1", "yes", "on", "вкл"):
                value = True
            elif low in ("false", "нет", "0", "no", "off", "выкл"):
                value = False
            else:
                raise ValueError("да/нет или true/false")
        elif key in ["LEVERAGE", "AVG_LEVELS", "MAX_OPEN_TRADES", "CHECK_INTERVAL"]:
            value = int(text)
        else:
            value = float(text.replace(",", "."))

        cfg = read_config()
        cfg[key] = value

        if write_config(cfg):
            label = PARAM_LABELS.get(key, key)
            bot.reply_to(
                message,
                f"Сохранено: {label} = {value}",
                reply_markup=create_main_keyboard()
            )
        else:
            bot.reply_to(message, "Не удалось сохранить файл", reply_markup=create_main_keyboard())

    except Exception as e:
        bot.reply_to(message, f"Ошибка: {str(e)}\nПопробуйте заново", reply_markup=create_main_keyboard())

# Запуск
print("Telegram-бот запущен")
try:
    bot.send_message(
        TG_CHAT_ID,
        "Управление ботом онлайн\nВыберите действие ниже",
        reply_markup=create_main_keyboard()
    )
except Exception as e:
    print("Ошибка приветствия:", e)

bot.polling(none_stop=True)