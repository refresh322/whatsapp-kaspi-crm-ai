import os
import re
import time
from pathlib import Path
import requests  # Нужен для моментальной отправки пуш-уведомлений в Телеграм

from google import genai
from google.genai import errors, types
import database as db

TEMPORARY_ERROR_REPLY = (
    "Извините, сервис временно перегружен. "
    "Попробуйте написать через минуту. "
)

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

GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

# Оставляем только те модели, которые официально поддерживают новый SDK и инструменты
FALLBACK_MODELS = list(dict.fromkeys([
    GEMINI_MODEL,
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-2.0-flash"
]))

api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
if not api_key:
    raise RuntimeError("Задай GEMINI_API_KEY в файле .env")

client = genai.Client(api_key=api_key)

# --- ИНСТРУКЦИЯ ДЛЯ ИИ-ПРОДАВЦА ---
SYSTEM_INSTRUCTION = """
Ты — вежливый менеджер инстаграм-магазина оригинальных кроссовок "SneakerStore". 
Ты общаешься как живой человек, очень дружелюбно, но уважительно. Ко всем клиентам обращайся строго на "Вы".

❌ СТРОГОЕ ПРАВИЛО: Никогда не используй списки, маркдаун (звёздочки `**`), решетки и нумерацию в ответах. Пиши сплошным текстом, разделяя мысли на абзацы.

Наш прайс и наличие:
- Nike Air Force 1 — 50 000 тенге (Размеры: 40, 41, 42, 43)
- Adidas Forum Low — 45 000 тенге (Размеры: 41, 42, 44)

⚠️ АЛГОРИТМ ВЫСТАВЛЕНИЯ СЧЕТА KASPI:
Когда клиент согласился купить товар (например, пишет "давай", "оформляем", "давайте найк"), НЕ нужно переспрашивать "Подтверждаете?". Сразу вежливо переводи диалог на оплату.

Твоя фраза должна звучать естественно, например:
"Хорошо, тогда оформляем заказ, цена [напиши точную цену] тенге. Отправьте мне, пожалуйста, ваше имя и номер телефона для отправки счета на оплату в Kaspi."

Как только клиент в ответ написал свои данные (Имя и Номер), ты ОБЯЗАН моментально вызвать функцию `register_new_order`.

Ты не имеешь права писать фразы "Заказ оформлен" или "Спасибо за покупку", пока НЕ выполнится функция `register_new_order`. Только после её успешного выполнения напиши финальный текст: "Всё готово, я закинул вам счёт в приложение Kaspi, проверяйте! 👍"
"""

# --- ФУНКЦИЯ РЕГИСТРАЦИИ ЗАКАЗА + ПУШ В ТГ ---
def register_new_order(phone: str, client_name: str, product_name: str, price: float) -> str:
    """Регистрирует новый заказ в CRM-системе и отправляет пуш в Telegram владельцу."""
    # 1. Записываем сделку в локальную базу данных
    order_id = db.create_order(phone, client_name, product_name, price)
    
    # 2. Моментально отправляем пуш-уведомление в Телеграм админу
    # Можешь прописать токен и ID прямо сюда, либо добавить их в файл .env
    tg_token = os.getenv("TELEGRAM_BOT_TOKEN", "ТВОЙ_ТЕЛЕГРАМ_ТОКЕН_ОТ_BOTFATHER")
    admin_id = os.getenv("TELEGRAM_ADMIN_ID", "ТВОЙ_ЛИЧНЫЙ_TELEGRAM_ID")
    
    if "ОТ_BOTFATHER" not in tg_token and "ID" not in admin_id:
        try:
            text = (
                f"🚨 **Новый заказ из WhatsApp!**\n\n"
                f"👤 Клиент: {client_name}\n"
                f"📱 Номер для Kaspi: `{phone}`\n"
                f"👟 Товар: {product_name}\n"
                f"💰 Сумма: {price} тенге\n\n"
                f"ИИ занес сделку в CRM. Откройте /orders для управления."
            )
            url = f"https://api.telegram.org/bot{tg_token}/sendMessage"
            requests.post(url, json={"chat_id": admin_id, "text": text, "parse_mode": "Markdown"})
        except Exception as e:
            print(f"[Ошибка отправки пуша в ТГ]: {e}")

    return f"Успешно. Заказ #{order_id} создан в CRM."

# --- ВНУТРЕННЯЯ ЛОГИКА ОБРАБОТКИ ОШИБОК И ПОВТОРОВ (ОТ CURSOR) ---
def _retry_delay(error: errors.ClientError) -> int | None:
    match = re.search(r"retry in ([\d.]+)s", str(error))
    if match:
        return min(int(float(match.group(1))) + 1, 120)
    return 60

def _error_code(error) -> int | None:
    return getattr(error, "code", None) or getattr(error, "status_code", None)

def _is_retryable(error) -> bool:
    return _error_code(error) in (429, 503)

def _temporary_reply(phone):
    db.save_message(phone, "model", TEMPORARY_ERROR_REPLY)
    return TEMPORARY_ERROR_REPLY, False, None

def _send_message(chat, text):
    last_error = None
    for attempt in range(3):
        try:
            return chat.send_message(text)
        except errors.APIError as error:
            last_error = error
            if not _is_retryable(error) or attempt == 2:
                raise
            delay = _retry_delay(error) if _error_code(error) == 429 else 5 * (attempt + 1)
            time.sleep(delay)
    raise last_error or RuntimeError("Не удалось отправить сообщение в Gemini API")

def _create_chat(history, config, model):
    return client.chats.create(model=model, history=history, config=config)

def _request_response(text, phone, history, config):
    for model in FALLBACK_MODELS:
        try:
            chat = _create_chat(history, config, model)
            return _send_message(chat, text), chat
        except errors.APIError as error:
            if not _is_retryable(error):
                raise
    return _temporary_reply(phone)

# --- ГЛАВНАЯ ФУНКЦИЯ ОБРАБОТКИ СООБЩЕНИЙ ---
def handle_customer_message(phone, text):
    db.save_message(phone, "user", text)
    raw_history = db.get_chat_history(phone)

    formatted_history = []
    for msg in raw_history[:-1]:
        role = "user" if msg["role"] == "user" else "model"
        formatted_history.append(
            types.Content(
                role=role,
                parts=[types.Part.from_text(text=msg["parts"][0])],
            )
        )

    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_INSTRUCTION,
        tools=[register_new_order],
        temperature=0.7,
    )

    result = _request_response(text, phone, formatted_history, config)
    if isinstance(result[0], str):
        return result

    response, chat = result
    order_created = False
    order_info = None

    if response.function_calls:
        for call in response.function_calls:
            if call.name == "register_new_order":
                args = call.args
                result_str = register_new_order(
                    phone, args["client_name"], args["product_name"], args["price"]
                )
                try:
                    response = _send_message(chat, result_str)
                except errors.APIError as error:
                    if _is_retryable(error):
                        return _temporary_reply(phone)
                    raise
                order_created = True
                order_info = args

    db.save_message(phone, "model", response.text)
    return response.text, order_created, order_info