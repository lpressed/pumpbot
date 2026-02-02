import telebot
import time
from requests.exceptions import ConnectionError, Timeout
from telebot.apihelper import ApiTelegramException

class TelegramHandler:
    def __init__(self, token: str, chat_id: str):
        self.bot = telebot.TeleBot(token)
        self.chat_id = chat_id

    def send_message(self, message: str, max_retries=3):
        for attempt in range(max_retries):
            try:
                self.bot.send_message(self.chat_id, message)
                print(f"[TG OK] {message[:50]}{'...' if len(message)>50 else ''}")
                return
            except (ConnectionError, Timeout, ApiTelegramException, Exception) as e:
                print(f"[TG RETRY {attempt+1}/{max_retries}] {type(e).__name__}: {e}")
                if attempt < max_retries - 1:
                    time.sleep(1.5 * (attempt + 1))  # 1.5s → 3s → 4.5s
        print(f"[TG FAIL] Не удалось отправить: {message[:100]}...")