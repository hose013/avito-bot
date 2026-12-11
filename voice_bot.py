import asyncio
import os
import sys
import tempfile
import subprocess

from aiogram import Bot, Dispatcher, F
from aiogram.types import Message
from faster_whisper import WhisperModel

# --- НАСТРОЙКИ ---
BOT_TOKEN = os.getenv("BOT_TOKEN")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# Загружаем модель Whisper "tiny" (самая быстрая, весит 75 МБ)
print("⏳ Загружаю модель Whisper (tiny)...")
model = WhisperModel("tiny", device="cpu", compute_type="int8")
print("✅ Модель загружена!")

# --- ОБРАБОТЧИК ГОЛОСОВЫХ И АУДИО ---
@dp.message(F.voice | F.audio)
async def handle_voice(message: Message):
    # В группах реагируем только на ответы боту
    if message.chat.type in ["group", "supergroup"]:
        if not message.reply_to_message or message.reply_to_message.from_user.id != bot.id:
            return

    status_msg = await message.reply("⏳ Слушаю и расшифровываю (может занять до 30 сек)...")
    
    file_id = message.voice.file_id if message.voice else message.audio.file_id
    file_info = await bot.get_file(file_id)
    
    # Скачиваем во временный файл
    with tempfile.NamedTemporaryFile(suffix=".ogg", delete=False) as tmp:
        tmp_path = tmp.name
    
    wav_path = tmp_path + ".wav"
    
    try:
        await bot.download_file(file_info.file_path, tmp_path)
        
        # Конвертируем в WAV (16kHz, моно) для стабильной работы Whisper
        subprocess.run(
            ["ffmpeg", "-i", tmp_path, "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", wav_path, "-y"], 
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True
        )
        
        # Распознаем текст
        segments, info = model.transcribe(wav_path, beam_size=5, language="ru")
        
        # Собираем текст из сегментов
        text = " ".join([segment.text for segment in segments]).strip()
        
        if not text:
            text = "🤷‍♂️ Не удалось разобрать слова (слишком тихо или музыка)."
            
        await status_msg.edit_text(f"📝 *Текст:*\n\n{text}", parse_mode="Markdown")
        
    except Exception as e:
        print(f"Ошибка: {e}")
        await status_msg.edit_text(f"❌ Ошибка распознавания: {str(e)[:100]}")
    finally:
        # Удаляем временные файлы
        for f in [tmp_path, wav_path]:
            if os.path.exists(f):
                try:
                    os.remove(f)
                except:
                    pass

# --- ГЛАВНЫЙ ЗАПУСК (ДЛЯ GITHUB ACTIONS) ---
async def main():
    print("⏳ Бот просыпается...")
    
    # Слушаем сообщения 40 секунд
    polling_task = asyncio.create_task(dp.start_polling(bot, polling_timeout=5))
    await asyncio.sleep(40)
    polling_task.cancel()

    print("💤 Бот завершил работу.")
    sys.exit(0)

if __name__ == "__main__":
    asyncio.run(main())
