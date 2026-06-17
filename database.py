import sqlite3

def init_db():
    conn = sqlite3.connect("crm_system.db")
    cursor = conn.cursor()
    
    # Добавили поле address TEXT
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            phone TEXT NOT NULL,
            client_name TEXT,
            product TEXT,
            price REAL,
            address TEXT,
            status TEXT DEFAULT 'Новый'
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            phone TEXT NOT NULL,
            role TEXT NOT NULL,
            message TEXT NOT NULL
        )
    ''')
    conn.commit()
    conn.close()

def save_message(phone, role, message):
    conn = sqlite3.connect("crm_system.db")
    cursor = conn.cursor()
    cursor.execute("INSERT INTO history (phone, role, message) VALUES (?, ?, ?)", (phone, role, message))
    conn.commit()
    conn.close()

def get_chat_history(phone):
    conn = sqlite3.connect("crm_system.db")
    cursor = conn.cursor()
    cursor.execute("SELECT role, message FROM history WHERE phone = ? ORDER BY id ASC", (phone,))
    rows = cursor.fetchall()
    conn.close()
    return [{"role": r, "parts": [m]} for r, m in rows]

def create_order(phone, name, product, price):
    conn = sqlite3.connect("crm_system.db")
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO orders (phone, client_name, product, price) VALUES (?, ?, ?, ?)",
        (phone, name, product, price)
    )
    order_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return order_id

# Новая функция: сохраняет адрес в уже существующий заказ клиента
def save_order_address(phone, address):
    conn = sqlite3.connect("crm_system.db")
    cursor = conn.cursor()
    # Ищем самый последний заказ этого клиента по номеру телефона
    cursor.execute(
        "UPDATE orders SET address = ? WHERE phone = ? AND status != 'Отменен' ORDER BY id DESC LIMIT 1",
        (address, phone)
    )
    conn.commit()
    conn.close()

def get_orders_by_status(status):
    conn = sqlite3.connect("crm_system.db")
    cursor = conn.cursor()
    # Вытаскиваем теперь еще и поле address (6-е по счету)
    cursor.execute("SELECT id, phone, client_name, product, price, address FROM orders WHERE status = ?", (status,))
    rows = cursor.fetchall()
    conn.close()
    return rows

def update_order_status(order_id, new_status):
    conn = sqlite3.connect("crm_system.db")
    cursor = conn.cursor()
    cursor.execute("UPDATE orders SET status = ? WHERE id = ?", (new_status, order_id))
    conn.commit()
    conn.close()