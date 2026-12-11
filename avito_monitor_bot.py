import asyncio
import json
import os
import subprocess
import sys

from aiogram import Bot, Dispatcher
from aiogram.filters import Command
from aiogram.types import Message
from avito_sdk import AvitoClient

# --- НАСТРОЙКИ ---
BOT_TOKEN = os.getenv("BOT_TOKEN", "9265363862:AAE7PadnfGbrMMlFVNAc-xLGku1VCAeMckw")
DB_FILE = "searches.json"

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

def load_db():
    if os.path.exists(DB_FILE):
        with open(DB_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

def save_db(data):
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

# --- ОБРАБОТЧИКИ КОМАНД ---
@dp.message(Command("start"))
async def cmd_start(message: Message):
    await message.answer(
        "Привет! Я бот для мониторинга Авито.\n\n"
        "Отправь мне ссылку на поисковую выдачу, и я буду присылать новые объявления."
    )

@dp.message()
async def handle_url(message: Message):
    text = message.text
    if "avito.ru" in text and ("http://" in text or "https://" in text):
        db = load_db()
        user_id = str(message.from_user.id)
        
        if user_id not in db:
            db[user_id] = []
            
        if text in db[user_id]:
            await message.answer("⚠️ Ты уже следишь за этой ссылкой.")
            return
            
        db[user_id].append({"url": text, "last_seen_id": 0})
        save_db(db)
        await message.answer(f"✅ Принято! Начинаю следить: {text}")
    else:
        await message.answer("Пожалуйста, отправь мне ссылку на поиск с Авито.")

# --- ЛОГИКА ПРОВЕРКИ АВИТО ---
async def check_avito():
    db = load_db()
    if not db:
        print("Нет сохраненных поисков.")
        return

    client = AvitoClient()
    db_updated = False

    for user_id, searches in db.items():
        for search in searches:
            url = search["url"]
            last_seen_id = search["last_seen_id"]
            
            try:
                print(f"🔍 Проверяю: {url}")
                                # Выполняем синхронный поиск в отдельном потоке с таймаутом 15 секунд
                try:
                    # Заменяем мобильную ссылку на обычную, если пользователь скинул m.avito.ru
                    clean_url = url.replace("m.avito.ru", "www.avito.ru")
                    
                    items = await asyncio.wait_for(
                        asyncio.to_thread(client.get_items, url=clean_url, limit=5),
                        timeout=15.0
                    )
                except asyncio.TimeoutError:
                    print(f"⏳ Таймаут (15 сек) при проверке {url}. Авито блокирует IP.")
                    continue
                
                if not items:
                    continue

                max_id_in_batch = last_seen_id
                for item in reversed(items):
                    if item.id > last_seen_id:
                        message = (
                            f"🎉 *Новое объявление!*\n\n"
                            f"*{item.title}*\n"
                            f"💰 Цена: {item.price} ₽\n"
                            f"📍 {item.location}\n"
                            f"🔗 [Открыть на Авито]({item.url})"
                        )
                        await bot.send_message(int(user_id), message, parse_mode="Markdown", disable_web_page_preview=True)
                        max_id_in_batch = max(max_id_in_batch, item.id)
                        db_updated = True
                
                search["last_seen_id"] = max_id_in_batch

            except Exception as e:
                print(f"❌ Ошибка при проверке {url}: {e}")

    if db_updated:
        save_db(db)
        print("💾 База обновлена.")

# --- ГЛАВНЫЙ ЗАПУСК ---
async def main():
    print("⏳ Бот просыпается...")
    
    try:
        polling_task = asyncio.create_task(dp.start_polling(bot, polling_timeout=5))
        await asyncio.sleep(40)
        polling_task.cancel()
    except Exception as e:
        print(f"Ошибка при чтении сообщений: {e}")

    print("🚀 Начинаю проверку Авито...")
    await check_avito()

    if os.getenv("GITHUB_ACTIONS") == "true":
        print("📤 Сохраняю базу в GitHub...")
        subprocess.run(["git", "config", "--global", "user.name", "GitHub Action"])
        subprocess.run(["git", "config", "--global", "user.email", "action@github.com"])
        subprocess.run(["git", "add", DB_FILE])
        subprocess.run(["git", "commit", "-m", "Автообновление базы Авито [skip ci]"])
        subprocess.run(["git", "push"])

    print("💤 Бот завершил работу. Засыпаю.")
    sys.exit(0)

if __name__ == "__main__":
    asyncio.run(main())
