import asyncio
import os
import sqlite3
from pathlib import Path
from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
import database as db

# --- ЗАГРУЗКА НАСТРОЕК ИЗ .ENV ---
def _load_env():
    env_path = Path(__file__).parent / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())

_load_env()

TG_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
if not TG_TOKEN or "ТВОЙ" in TG_TOKEN:
    raise RuntimeError("Задай реальный TELEGRAM_BOT_TOKEN в файле .env")

bot = Bot(token=TG_TOKEN)
dp = Dispatcher()

# Вспомогательная функция, чтобы всегда брать самые свежие данные (включая адрес) прямо из базы
def fetch_order_by_id(order_id):
    conn = sqlite3.connect("crm_system.db")
    cursor = conn.cursor()
    cursor.execute("SELECT id, phone, client_name, product, price, address, status FROM orders WHERE id = ?", (order_id,))
    row = cursor.fetchone()
    conn.close()
    return row

def get_order_keyboard(order_id, current_status="Новый"):
    buttons = []
    if current_status == "Новый":
        buttons.append([InlineKeyboardButton(text="💰 Выставил счёт в Kaspi", callback_data=f"status_invoice_{order_id}")])
    elif current_status == "Счёт выставлен":
        buttons.append([InlineKeyboardButton(text="✅ Клиент оплатил (В архив)", callback_data=f"status_paid_{order_id}")])
        
    if current_status != "Оплачен" and current_status != "Отменен":
        buttons.append([InlineKeyboardButton(text="❌ Отменить заказ", callback_data=f"status_cancel_{order_id}")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

# Красивый конструктор текста, который сохраняет структуру карточки при любых изменениях
def build_order_text(order):
    order_id, phone, name, product, price, address, status = order
    
    if status == "Новый":
        status_icon = "🆕"
    elif status == "Счёт выставлен":
        status_icon = "⏳"
    elif status == "Оплачен":
        status_icon = "✅"
    else:
        status_icon = "❌"
        
    display_address = address if address else "Ожидается от клиента... ⏱️"
    
    text = (
        f"📦 **Заказ #{order_id}**\n\n"
        f"👤 Клиент: {name}\n"
        f"📱 Номер для Kaspi: `{phone}`\n"
        f"👟 Товар: {product}\n"
        f"💰 Сумма к оплате: {price} тенге\n"
        f"📍 Адрес доставки: {display_address}\n\n"
        f"📊 Статус: {status_icon} {status}"
    )
    return text

@dp.message(F.text == "/start")
async def cmd_start(message: Message):
    await message.answer("👋 Добро пожаловать в Kaspi CRM Админку!\n\nКоманды:\n📦 /orders — Посмотреть активные заказы")

@dp.message(F.text == "/orders")
async def show_new_orders(message: Message):
    new_orders = db.get_orders_by_status("Новый")
    invoiced_orders = db.get_orders_by_status("Счёт выставлен")
    all_orders = new_orders + invoiced_orders
    
    if not all_orders:
        await message.answer("🎉 Все заказы обработаны, активных счетов нет!")
        return
        
    for order in all_orders:
        order_id = order[0]
        full_order = fetch_order_by_id(order_id)
        text = build_order_text(full_order)
        await message.answer(text, reply_markup=get_order_keyboard(order_id, full_order[6]), parse_mode="Markdown")

@dp.callback_query(F.data.startswith("status_"))
async def handle_status_change(callback: CallbackQuery):
    data_parts = callback.data.split("_")
    action = data_parts[1]
    order_id = int(data_parts[2])
    
    if action == "invoice":
        new_status = "Счёт выставлен"
    elif action == "paid":
        new_status = "Оплачен"
    else:
        new_status = "Отменен"
        
    db.update_order_status(order_id, new_status)
    
    # Берем обновленный заказ из базы, чтобы зафиксировать изменения
    updated_order = fetch_order_by_id(order_id)
    text = build_order_text(updated_order)
    
    if new_status == "Оплачен":
        # ТЕПЕРЬ ТЕКСТ НЕ СТИРАЕТСЯ! Карточка остается целой, просто уходят кнопки и пишется статус архива
        await callback.message.edit_text(
            f"{text}\n\n📥 **Заказ успешно заархивирован.**",
            reply_markup=None,
            parse_mode="Markdown"
        )
    else:
        # Для выставленного счета просто плавно обновляем статус и переключаем кнопку
        await callback.message.edit_text(
            text,
            reply_markup=get_order_keyboard(order_id, new_status),
            parse_mode="Markdown"
        )
    await callback.answer()

async def main():
    print("Telegram админ-бот запущен...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())