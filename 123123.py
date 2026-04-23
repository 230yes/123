import asyncio
import logging
import json
import os
from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from aiogram.fsm.storage.memory import MemoryStorage

# ===== НАСТРОЙКИ =====
TOKEN = "6861486624:AAFD9hbky8tpK16X6hVqxLh8DQ6fBrrwm4I"   # ваш токен
TRIGGER_VALUE = "tg-kanal322"                            # callback_data кнопки
CHANNEL_CONFIG_FILE = "channel_config.json"              # файл для сохранения ID канала
# =====================

logging.basicConfig(level=logging.INFO)
bot = Bot(token=TOKEN)
storage = MemoryStorage()
dp = Dispatcher(storage=storage)

# ---- Работа с сохранением канала в файл ----
def save_channel_info(channel_id: int, channel_title: str = None):
    data = {
        "channel_id": channel_id,
        "channel_title": channel_title
    }
    with open(CHANNEL_CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def load_channel_info():
    if not os.path.exists(CHANNEL_CONFIG_FILE):
        return None, None
    with open(CHANNEL_CONFIG_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data.get("channel_id"), data.get("channel_title")

# -------------------------------------------

class CreatePostStates(StatesGroup):
    waiting_for_post_text = State()
    waiting_for_button_text = State()

@dp.message(Command("start"))
async def cmd_start(message: Message):
    await message.answer(
        "👋 Привет! Я создаю посты с кнопкой.\n"
        "При нажатии на кнопку callback_data = 'tg-kanal322'.\n\n"
        "📌 Команды:\n"
        "/create – создать новый пост\n"
        "/setchannel – настроить канал для автоматической публикации (перешлите любое сообщение из канала)\n"
        "/channelinfo – показать текущий настроенный канал"
    )

@dp.message(Command("setchannel"))
async def cmd_setchannel(message: Message):
    await message.answer(
        "🔄 Чтобы настроить канал, перешлите мне ЛЮБОЕ сообщение из этого канала.\n"
        "Просто нажмите на сообщение в канале → 'Переслать' → выберите меня.\n\n"
        "Я запомню этот канал и буду отправлять туда все посты."
    )

@dp.message(F.forward_from_chat)   # обрабатываем только пересланные из каналов
async def process_forwarded_channel(message: Message):
    channel = message.forward_from_chat
    if channel.type == "channel":
        channel_id = channel.id
        channel_title = channel.title or f"ID {channel_id}"
        save_channel_info(channel_id, channel_title)
        await message.answer(
            f"✅ Канал настроен!\n"
            f"📢 Название: {channel_title}\n"
            f"🆔 ID: {channel_id}\n\n"
            f"Теперь все посты, создаваемые через /create, будут дублироваться в этот канал."
        )
    else:
        await message.answer("❌ Пожалуйста, перешлите сообщение именно из канала (не от пользователя).")

@dp.message(Command("channelinfo"))
async def cmd_channelinfo(message: Message):
    channel_id, channel_title = load_channel_info()
    if channel_id:
        await message.answer(
            f"📡 Текущий канал для публикации:\n"
            f"Название: {channel_title}\n"
            f"ID: {channel_id}\n\n"
            f"Чтобы сменить канал, используйте /setchannel"
        )
    else:
        await message.answer("❌ Канал не настроен. Используйте /setchannel, чтобы указать канал.")

@dp.message(Command("create"))
async def cmd_create(message: Message, state: FSMContext):
    await state.set_state(CreatePostStates.waiting_for_post_text)
    await message.answer("📝 Введите текст поста:")

@dp.message(StateFilter(CreatePostStates.waiting_for_post_text))
async def process_post_text(message: Message, state: FSMContext):
    post_text = message.text.strip()
    if not post_text:
        await message.answer("Текст не может быть пустым. Попробуйте снова.")
        return
    await state.update_data(post_text=post_text)
    await state.set_state(CreatePostStates.waiting_for_button_text)
    await message.answer("🔘 Теперь введите текст, который будет на кнопке:")

@dp.message(StateFilter(CreatePostStates.waiting_for_button_text))
async def process_button_text(message: Message, state: FSMContext):
    button_text = message.text.strip()
    if not button_text:
        await message.answer("Текст кнопки не может быть пустым. Попробуйте снова.")
        return

    user_data = await state.get_data()
    post_text = user_data["post_text"]

    # Кнопка
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=button_text, callback_data=TRIGGER_VALUE)]
        ]
    )

    # 1. Отправляем пост самому пользователю (создателю)
    await message.answer(post_text, reply_markup=keyboard)
    await message.answer("✅ Пост с кнопкой отправлен вам!")

    # 2. Отправляем копию в настроенный канал (если есть)
    channel_id, channel_title = load_channel_info()
    if channel_id:
        try:
            await bot.send_message(
                chat_id=channel_id,
                text=post_text,
                reply_markup=keyboard
            )
            logging.info(f"Пост отправлен в канал {channel_title} ({channel_id})")
        except Exception as e:
            logging.error(f"Не удалось отправить пост в канал: {e}")
            await message.answer(f"⚠️ Не удалось отправить пост в канал. Убедитесь, что бот администратор канала.\nОшибка: {e}")
    else:
        await message.answer("ℹ️ Канал для публикации не настроен. Используйте /setchannel, чтобы добавить канал.")

    await state.clear()

@dp.callback_query(F.data == TRIGGER_VALUE)
async def handle_button_click(callback: CallbackQuery):
    await callback.answer()   # просто убираем "часики"

@dp.message()
async def unknown_command(message: Message):
    await message.answer("❓ Неизвестная команда. Используйте /start для списка команд.")

async def main():
    logging.info("Бот запущен")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())