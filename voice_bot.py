import asyncio
import os
import sys
import tempfile

from aiogram import Bot, Dispatcher, F
from aiogram.types import Message
from faster_whisper import WhisperModel

# --- НАСТРОЙКИ ---
BOT_TOKEN = os.getenv("BOT_TOKEN")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# Загружаем модель Whisper "tiny"
print("⏳ Загружаю модель Whisper (tiny)...")
model = WhisperModel("tiny", device="cpu", compute_type="int8")
print("✅ Модель загружена!")

# --- ОБРАБОТЧИК ГОЛОСОВЫХ ---
@dp.message(F.voice | F.audio)
async def handle_voice(message: Message):
    if message.chat.type in ["group", "supergroup"]:
        if not message.reply_to_message or message.reply_to_message.from_user.id != bot.id:
            return

    status_msg = await message.reply("⏳ Слушаю и расшифровываю (может занять до 30 сек)...")
    
    file_id = message.voice.file_id if message.voice else message.audio.file_id
    file_info = await bot.get_file(file_id)
    
    with tempfile.NamedTemporaryFile(suffix=".ogg", delete=False) as tmp:
        tmp_path = tmp.name
    
    try:
        await bot.download_file(file_info.file_path, tmp_path)
        
        # Запускаем распознавание в отдельном потоке, чтобы не вешать бота
        def transcribe_audio():
            segments, info = model.transcribe(tmp_path, beam_size=5, language="ru")
            return " ".join([segment.text for segment in segments]).strip()
            
        text = await asyncio.to_thread(transcribe_audio)
        
        if not text:
            text = "🤷‍♂️ Не удалось разобрать слова."
            
        await status_msg.edit_text(f"📝 *Текст:*\n\n{text}", parse_mode="Markdown")
        
    except Exception as e:
        print(f"Ошибка: {e}")
        await status_msg.edit_text(f"❌ Ошибка распознавания: {str(e)[:100]}")
    finally:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except:
                pass

# --- ГЛАВНЫЙ ЗАПУСК ---
async def main():
    print("⏳ Бот просыпается...")
    polling_task = asyncio.create_task(dp.start_polling(bot, polling_timeout=5))
    await asyncio.sleep(40)
    polling_task.cancel()
    print("💤 Бот завершил работу.")
    sys.exit(0)

if __name__ == "__main__":
    asyncio.run(main())
