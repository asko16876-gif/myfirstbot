import asyncio
import json
import logging
import os
from datetime import datetime
from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    KeyboardButton,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
    Message,
)
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID_STR = os.getenv("ADMIN_ID")

if not BOT_TOKEN or not ADMIN_ID_STR:
    raise ValueError("Ошибка: Убедитесь, что в файле .env прописаны BOT_TOKEN и ADMIN_ID!")

ADMIN_ID = int(ADMIN_ID_STR)
DB_FILE = "database.json"

def load_db():
    if not os.path.exists(DB_FILE):
        return {"users": {}, "messages": {}}
    try:
        with open(DB_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"users": {}, "messages": {}}

def save_db(data):
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=4)

def get_user(telegram_id):
    data = load_db()
    return data["users"].get(str(telegram_id))

def save_user(telegram_id, first_name, last_name, username, phone):
    data = load_db()
    uid = str(telegram_id)
    is_new = uid not in data["users"]
    reg_date = (
        data["users"][uid].get("reg_date", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        if not is_new
        else datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    )

    data["users"][uid] = {
        "telegram_id": telegram_id,
        "first_name": first_name,
        "last_name": last_name,
        "username": username or "Отсутствует",
        "phone": phone,
        "reg_date": reg_date,
    }
    save_db(data)

def link_message(admin_msg_id, client_id):
    data = load_db()
    data["messages"][str(admin_msg_id)] = client_id
    save_db(data)

def get_client_by_admin_msg(admin_msg_id):
    data = load_db()
    return data["messages"].get(str(admin_msg_id))

class RegState(StatesGroup):
    name = State()
    surname = State()
    phone = State()

class UpdateState(StatesGroup):
    name = State()
    surname = State()
    phone = State()

class SupportState(StatesGroup):
    msg = State()

def kb_phone():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Поделиться контактом", request_contact=True)],
            [KeyboardButton(text="Отмена")],
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )

def kb_menu():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Мои данные"), KeyboardButton(text="Изменить данные")],
            [KeyboardButton(text="Обратиться в поддержку")],
        ],
        resize_keyboard=True,
    )

def kb_cancel():
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="Отмена")]], resize_keyboard=True
    )

router = Router()

@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    user = get_user(message.from_user.id)
    if user:
        await message.answer(
            f"С возвращением, {user['first_name']}! Вы уже зарегистрированы.",
            reply_markup=kb_menu(),
        )
    else:
        await message.answer(
            "Добро пожаловать в учебный центр DrivePro!\nДля регистрации введите ваше Имя:",
            reply_markup=kb_cancel(),
        )
        await state.set_state(RegState.name)

@router.message(F.text == "Отмена")
async def cancel_any(message: Message, state: FSMContext):
    await state.clear()
    user = get_user(message.from_user.id)
    if user:
        await message.answer("Действие отменено.", reply_markup=kb_menu())
    else:
        await message.answer("Регистрация отменена. Введите /start", reply_markup=ReplyKeyboardRemove())

        @router.message(RegState.name, F.text)
        async def reg_name(message: Message, state: FSMContext):
            await state.update_data(name=message.text)
            await message.answer("Введите вашу Фамилию:")
            await state.set_state(RegState.surname)

@router.message(RegState.surname, F.text)
async def reg_surname(message: Message, state: FSMContext):
    await state.update_data(surname=message.text)
    await message.answer(
        "Теперь отправьте ваш номер телефона с помощью кнопки ниже",
        reply_markup=kb_phone(),
    )
    await state.set_state(RegState.phone)

@router.message(RegState.phone, F.content_type == "contact")
async def reg_phone(message: Message, state: FSMContext):
    if message.contact.user_id != message.from_user.id:
        await message.answer("Пожалуйста, отправьте именно СВОЙ контакт через кнопку.")
        return
    data = await state.get_data()
    save_user(
        message.from_user.id,
        data["name"],
        data["surname"],
        message.from_user.username,
        message.contact.phone_number,
    )
    await state.clear()
    await message.answer("Регистрация успешно завершена!", reply_markup=kb_menu())

@router.message(RegState.phone)
async def reg_phone_err(message: Message):
    await message.answer("Используйте кнопку для отправки контакта", reply_markup=kb_phone())

@router.message(F.text == "Мои данные")
async def my_data(message: Message):
    u = get_user(message.from_user.id)
    if not u:
        await message.answer("Вы не зарегистрированы. Введите /start")
        return
    await message.answer(
        f"Ваши данные:\n\nИмя: {u['first_name']}\nФамилия: {u['last_name']}\nUsername: @{u['username']}\nТелефон: {u['phone']}\nРегистрация: {u['reg_date']}",
        reply_markup=kb_menu(),
    )

@router.message(F.text == "Изменить данные")
async def upd_start(message: Message, state: FSMContext):
    if not get_user(message.from_user.id):
        return
    await message.answer("Введите новое Имя:", reply_markup=kb_cancel())
    await state.set_state(UpdateState.name)

@router.message(UpdateState.name, F.text)
async def upd_name(message: Message, state: FSMContext):
    await state.update_data(name=message.text)
    await message.answer("Введите новую Фамилию:")
    await state.set_state(UpdateState.surname)

@router.message(UpdateState.surname, F.text)
async def upd_surname(message: Message, state: FSMContext):
    await state.update_data(surname=message.text)
    await message.answer("Отправьте новый номер телефона кнопкой:", reply_markup=kb_phone())
    await state.set_state(UpdateState.phone)

@router.message(UpdateState.phone, F.content_type == "contact")
async def upd_phone(message: Message, state: FSMContext):
    if message.contact.user_id != message.from_user.id:
        return
    data = await state.get_data()
    save_user(
        message.from_user.id,
        data["name"],
        data["surname"],
        message.from_user.username,
        message.contact.phone_number,
    )
    await state.clear()
    await message.answer("Данные успешно обновлены!", reply_markup=kb_menu())

@router.message(F.text == "Обратиться в поддержку")
async def sup_start(message: Message, state: FSMContext):
    if not get_user(message.from_user.id):
        await message.answer("Сначала зарегистрируйтесь через /start")
        return
    await message.answer("Напишите ваше обращение или отправьте файл/фото администратору:", reply_markup=kb_cancel())
    await state.set_state(SupportState.msg)

@router.message(SupportState.msg)
async def sup_send(message: Message, state: FSMContext):
    u = get_user(message.from_user.id)
    if not u:
        return
    
    info = f"Обращение от клиента:\n{u['first_name']} {u['last_name']} (@{u['username']})\nID: {u['telegram_id']}\nТелефон: {u['phone']}\n---"
    await message.bot.send_message(chat_id=ADMIN_ID, text=info)
    fwd = await message.send_copy(chat_id=ADMIN_ID)
    link_message(fwd.message_id, u["telegram_id"])

    await state.clear()
    await message.answer("Ваше обращение отправлено администрации!", reply_markup=kb_menu())

    @router.message(F.chat.id == ADMIN_ID)
    async def admin_reply(message: Message):
        if not message.reply_to_message:
            return
    client_id = get_client_by_admin_msg(message.reply_to_message.message_id)
    if client_id:
        try:
            await message.send_copy(chat_id=client_id)
        except Exception as e:
            await message.answer(f"Ошибка отправки: {e}")

async def main():
    logging.basicConfig(level=logging.INFO)
    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher()
    dp.include_router(router)
    await dp.start_polling(bot)

async def main():
    print("Бот запускается...", flush=True)
    logging.basicConfig(level=logging.INFO)
    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher()
    dp.include_router(router)
    print("polling запущен!", flush=True)
    await dp.start_polling(bot)

async def main():
    # Включаем подробные логи, чтобы видеть каждый шаг бота
    logging.basicConfig(level=logging.DEBUG) 
    print("Бот запускается...", flush=True)
    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher()
    dp.include_router(router)
    print("polling запущен!", flush=True)
    await dp.start_polling(bot)

if __name__ == "main":
    asyncio.run(main())