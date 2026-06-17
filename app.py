from flask import Flask, request, jsonify
import ai_agent
import database as db
import requests

app = Flask(__name__)

# Сюда будут приходить сообщения из Ватсапа (через GreenAPI или аналог)
@app.route("/webhook/whatsapp", methods=["POST"])
def whatsapp_webhook():
    data = request.json
    
    # Структура JSON зависит от провайдера, это примерный стандарт для GreenAPI:
    try:
        phone = data["senderData"]["sender"] # Номер отправителя (например, "77071234567@c.us")
        text = data["messageData"]["textMessageData"]["textMessage"]
        
        # Передаем сообщение в ИИ-агента
        ai_response, is_ordered, order_info = ai_agent.handle_customer_message(phone, text)
        
        # ТУТ КОД ОТПРАВКИ ОТВЕТА НАЗАД В WHATSAPP
        # В реальном GreenAPI это был бы POST запрос на их URL:
        # requests.post(f"https://api.green-api.com/waInstance.../sendMessage/...", json={"chatId": phone, "message": ai_response})
        print(f"\n[WhatsApp] Ответ клиенту {phone}: {ai_response}")
        
        # Если ИИ создал заказ — шлем пуш в Телеграм владельцу бизнеса
        if is_ordered:
            send_telegram_notification(order_info, phone)
            
        return jsonify({"status": "success"}), 200
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 400

def send_telegram_notification(info, phone):
    # Функция отправки уведомления в Телеграм (настроим через бота)
    # Напрямую шлем запрос к API Telegram для скорости
    BOT_TOKEN = "ТВОЙ_ТЕЛЕГРАМ_ТОКЕН"
    ADMIN_ID = "ТВОЙ_ЛИЧНЫЙ_TELEGRAM_ID"
    text = f"🚨 **Новый заказ из WhatsApp!**\n\n👤 Клиент: {info['client_name']}\n📱 Тел: {phone}\n📦 Товар: {info['product_name']}\n💰 Сумма: {info['price']} тенге\n\nИИ успешно занес сделку в CRM."
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    requests.post(url, json={"chat_id": ADMIN_ID, "text": text, "parse_mode": "Markdown"})

if __name__ == "__main__":
    db.init_db()
    print("Сервер CRM запущен и готов к тестам!")
    app.run(port=5000)