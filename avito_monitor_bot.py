import asyncio
import json
import os
import sqlite3
from datetime import datetime

from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton

from avito_sdk import AvitoClient  # Импортируем синхронный клиент

# --- НАСТРОЙКИ ---
BOT_TOKEN = "9265363862:AAE7PadnfGbrMMlFVNAc-xLGku1VCAeMckw"  # Замени на свой токен
DB_PATH = "avito_monitor.db"

# Инициализация бота и диспетчера
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# --- РАБОТА С БАЗОЙ ДАННЫХ ---
def init_db():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS searches (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            search_url TEXT UNIQUE,
            last_seen_id INTEGER DEFAULT 0
        )
    """)
    conn.commit()
    conn.close()

def add_search(user_id: int, search_url: str):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    try:
        cur.execute("INSERT INTO searches (user_id, search_url) VALUES (?, ?)", (user_id, search_url))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False  # Такой поиск уже есть
    finally:
        conn.close()

def get_all_searches():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT id, user_id, search_url, last_seen_id FROM searches")
    searches = cur.fetchall()
    conn.close()
    return searches

def update_last_seen_id(search_id: int, new_id: int):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("UPDATE searches SET last_seen_id = ? WHERE id = ?", (new_id, search_id))
    conn.commit()
    conn.close()

# --- ОСНОВНАЯ ЛОГИКА МОНИТОРИНГА ---
async def monitor_avito():
    print("🚀 Запущен фоновый мониторинг Авито...")
    client = AvitoClient()  # Создаём клиент для парсинга

    while True:
        searches = get_all_searches()
        for search_id, user_id, search_url, last_seen_id in searches:
            try:
                print(f"🔍 Проверяю: {search_url} (последний ID: {last_seen_id})")
                # Ищем объявления по сохранённой ссылке
                # limit=5 означает, что мы будем проверять только 5 самых новых объявлений
                                try:
                    # Выполняем синхронный поиск в отдельном потоке с таймаутом 15 секунд
                    items = await asyncio.wait_for(
                        asyncio.to_thread(client.search_by_url, url, limit=5),
                        timeout=15.0
                    )
                except asyncio.TimeoutError:
                    print(f"⏳ Таймаут (15 сек) при проверке {url}. Авито блокирует IP.")
                    continue 

                if not items:
                    continue

                new_items_found = False
                max_id_in_batch = last_seen_id

                # Обрабатываем объявления от новых к старым
                for item in reversed(items): # reversed, чтобы самые новые были в конце
                    if item.id > last_seen_id:
                        # Нашли новое объявление!
                        new_items_found = True
                        message = (
                            f"🎉 *Новое объявление!*\n\n"
                            f"*{item.title}*\n"
                            f"💰 Цена: {item.price} ₽\n"
                            f"📍 {item.location}\n"
                            f"🔗 [Открыть на Авито]({item.url})"
                        )
                        await bot.send_message(user_id, message, parse_mode="Markdown", disable_web_page_preview=True)
                        max_id_in_batch = max(max_id_in_batch, item.id)

                if new_items_found:
                    update_last_seen_id(search_id, max_id_in_batch)

            except Exception as e:
                print(f"❌ Ошибка при проверке {search_url}: {e}")

        # Пауза между проверками всех поисков (например, 5 минут)
        await asyncio.sleep(300) 

# --- ОБРАБОТЧИКИ КОМАНД БОТА ---
@dp.message(Command("start"))
async def cmd_start(message: Message):
    await message.answer(
        "Привет! Я бот для мониторинга новых объявлений на Авито.\n\n"
        "Просто отправь мне ссылку на поисковую выдачу с Авито, и я начну следить за новыми объявлениями по этому запросу.\n\n"
        "Например: `https://www.avito.ru/moskva/telefony?q=iphone+13`"
    )

@dp.message()
async def handle_url(message: Message):
    text = message.text
    if "avito.ru" in text and ("http://" in text or "https://" in text):
        # Пользователь прислал ссылку
        if add_search(message.from_user.id, text):
            await message.answer(f"✅ Принято! Начинаю следить за новыми объявлениями по этой ссылке: {text}")
        else:
            await message.answer("⚠️ Ты уже следишь за этой ссылкой.")
    else:
        await message.answer("Пожалуйста, отправь мне ссылку на поиск с Авито. Например, скопируй ссылку из адресной строки браузера.")

# --- ЗАПУСК ---
async def main():
    init_db()
    # Запускаем фоновый мониторинг
    asyncio.create_task(monitor_avito())
    # Запускаем бота
    print("✅ Бот запущен. Для остановки нажми Ctrl+C")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
