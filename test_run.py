import database as db
import ai_agent

db.init_db()
client_phone = "77479991877"

print("--- Симуляция чата в WhatsApp с ИИ-менеджером ---")
print("Пиши сообщения (для выхода введи 'exit'):\n")

while True:
    user_input = input("Вы (Клиент): ")
    if user_input.lower() == 'exit':
        break
        
    reply, is_ordered, order_info = ai_agent.handle_customer_message(client_phone, user_input)
    print(f"ИИ-Менеджер: {reply}")
    
    if is_ordered:
        print(f"\n⚡ [CRM СИСТЕМА]: Внимание! Автоматически создан заказ в базе данных!")
        print(f"Данные сделки: {order_info}\n")