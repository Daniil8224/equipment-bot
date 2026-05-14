import sqlite3
from datetime import datetime
import asyncio
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters, ContextTypes

# ========== НАСТРОЙКИ ==========
TOKEN = "8713199301:AAG9iMKS49jDH3HbJJqvadrHcOjs8-ql3uo"
ADMIN_IDS = [1004111677]  # Ваш ID


# ========== БАЗА ДАННЫХ ==========
def init_db():
    conn = sqlite3.connect('equipment.db')
    cur = conn.cursor()

    cur.execute('''
        CREATE TABLE IF NOT EXISTS items (
            id INTEGER PRIMARY KEY,
            name TEXT UNIQUE,
            total_quantity INTEGER
        )
    ''')

    cur.execute('''
        CREATE TABLE IF NOT EXISTS clients (
            id INTEGER PRIMARY KEY,
            name TEXT UNIQUE,
            phone TEXT
        )
    ''')

    cur.execute("PRAGMA table_info(transactions)")
    columns = [col[1] for col in cur.fetchall()]

    if not columns:
        cur.execute('''
            CREATE TABLE transactions (
                id INTEGER PRIMARY KEY,
                item_id INTEGER,
                client_id INTEGER,
                type TEXT,
                quantity INTEGER,
                date TEXT,
                return_date TEXT
            )
        ''')
    else:
        if 'client_id' not in columns:
            cur.execute('''
                CREATE TABLE transactions_new (
                    id INTEGER PRIMARY KEY,
                    item_id INTEGER,
                    client_id INTEGER,
                    type TEXT,
                    quantity INTEGER,
                    date TEXT,
                    return_date TEXT
                )
            ''')
            cur.execute('''
                INSERT INTO transactions_new (id, item_id, type, quantity, date, return_date)
                SELECT id, item_id, type, quantity, date, return_date FROM transactions
            ''')
            cur.execute("DROP TABLE transactions")
            cur.execute("ALTER TABLE transactions_new RENAME TO transactions")

    cur.execute("SELECT COUNT(*) FROM clients")
    if cur.fetchone()[0] == 0:
        cur.execute("INSERT INTO clients (name, phone) VALUES (?, ?)", ('Старый клиент', ''))

    cur.execute('''
        CREATE TABLE IF NOT EXISTS reminders (
            id INTEGER PRIMARY KEY,
            text TEXT,
            remind_datetime TEXT,
            is_done INTEGER DEFAULT 0
        )
    ''')

    conn.commit()
    conn.close()
    print("База данных готова!")


init_db()


# ========== ФУНКЦИИ БАЗЫ ==========
def get_items():
    conn = sqlite3.connect('equipment.db')
    cur = conn.cursor()
    cur.execute("SELECT id, name, total_quantity FROM items")
    items = cur.fetchall()
    conn.close()
    return items


def get_clients():
    conn = sqlite3.connect('equipment.db')
    cur = conn.cursor()
    cur.execute("SELECT id, name, phone FROM clients ORDER BY name")
    clients = cur.fetchall()
    conn.close()
    return clients


def add_client(name, phone=""):
    try:
        conn = sqlite3.connect('equipment.db')
        cur = conn.cursor()
        cur.execute("INSERT INTO clients (name, phone) VALUES (?, ?)", (name, phone))
        conn.commit()
        conn.close()
        return True
    except:
        return False


def delete_client(client_id):
    conn = sqlite3.connect('equipment.db')
    cur = conn.cursor()
    cur.execute("DELETE FROM clients WHERE id = ?", (client_id,))
    conn.commit()
    conn.close()


def update_client_phone(client_id, phone):
    conn = sqlite3.connect('equipment.db')
    cur = conn.cursor()
    cur.execute("UPDATE clients SET phone = ? WHERE id = ?", (phone, client_id))
    conn.commit()
    conn.close()


def add_item(name, quantity):
    try:
        conn = sqlite3.connect('equipment.db')
        cur = conn.cursor()
        cur.execute("INSERT INTO items (name, total_quantity) VALUES (?, ?)", (name, quantity))
        conn.commit()
        conn.close()
        return True
    except:
        return False


def update_quantity(item_id, new_quantity):
    conn = sqlite3.connect('equipment.db')
    cur = conn.cursor()
    cur.execute("UPDATE items SET total_quantity = ? WHERE id = ?", (new_quantity, item_id))
    conn.commit()
    conn.close()


def delete_item(item_id):
    conn = sqlite3.connect('equipment.db')
    cur = conn.cursor()
    cur.execute("DELETE FROM items WHERE id = ?", (item_id,))
    cur.execute("DELETE FROM transactions WHERE item_id = ?", (item_id,))
    conn.commit()
    conn.close()


def give_item(item_id, client_id, quantity, date):
    conn = sqlite3.connect('equipment.db')
    cur = conn.cursor()
    cur.execute("SELECT total_quantity FROM items WHERE id = ?", (item_id,))
    old_qty = cur.fetchone()[0]
    new_qty = old_qty - quantity
    cur.execute("UPDATE items SET total_quantity = ? WHERE id = ?", (new_qty, item_id))
    cur.execute('''
        INSERT INTO transactions (item_id, client_id, type, quantity, date, return_date) 
        VALUES (?, ?, 'give', ?, ?, NULL)
    ''', (item_id, client_id, quantity, date))
    conn.commit()
    conn.close()
    return new_qty


def return_item(transaction_id, quantity):
    conn = sqlite3.connect('equipment.db')
    cur = conn.cursor()
    cur.execute("SELECT item_id, client_id FROM transactions WHERE id = ?", (transaction_id,))
    item_id, client_id = cur.fetchone()
    cur.execute("UPDATE items SET total_quantity = total_quantity + ? WHERE id = ?", (quantity, item_id))
    cur.execute("UPDATE transactions SET return_date = ? WHERE id = ?",
                (datetime.now().strftime("%Y-%m-%d"), transaction_id))
    conn.commit()
    conn.close()


def get_history():
    conn = sqlite3.connect('equipment.db')
    cur = conn.cursor()
    cur.execute('''
        SELECT i.name, c.name, t.type, t.quantity, t.date, t.return_date
        FROM transactions t 
        JOIN items i ON t.item_id=i.id
        JOIN clients c ON t.client_id=c.id
        ORDER BY t.date DESC LIMIT 50
    ''')
    rows = cur.fetchall()
    conn.close()
    return rows


def get_pending_returns():
    conn = sqlite3.connect('equipment.db')
    cur = conn.cursor()
    cur.execute('''
        SELECT t.id, i.name, c.name, t.quantity, t.date
        FROM transactions t 
        JOIN items i ON t.item_id=i.id
        JOIN clients c ON t.client_id=c.id
        WHERE t.type = 'give' AND (t.return_date IS NULL OR t.return_date = '')
        ORDER BY t.date DESC
    ''')
    rows = cur.fetchall()
    conn.close()
    return rows


def add_reminder(text, remind_datetime):
    conn = sqlite3.connect('equipment.db')
    cur = conn.cursor()
    cur.execute("INSERT INTO reminders (text, remind_datetime, is_done) VALUES (?, ?, 0)", (text, remind_datetime))
    conn.commit()
    conn.close()


def get_reminders_to_send():
    conn = sqlite3.connect('equipment.db')
    cur = conn.cursor()
    cur.execute("SELECT id, text, remind_datetime FROM reminders WHERE is_done = 0 AND remind_datetime <= ?",
                (datetime.now().strftime("%Y-%m-%d %H:%M"),))
    reminders = cur.fetchall()
    conn.close()
    return reminders


def mark_reminder_done(reminder_id):
    conn = sqlite3.connect('equipment.db')
    cur = conn.cursor()
    cur.execute("UPDATE reminders SET is_done = 1 WHERE id = ?", (reminder_id,))
    conn.commit()
    conn.close()


# ========== КЛАВИАТУРЫ ==========
def get_main_keyboard(is_admin=False):
    keyboard = [
        [InlineKeyboardButton("📊 Остатки", callback_data="stock")],
        [InlineKeyboardButton("➕ Добавить оборудование", callback_data="add_item")],
        [InlineKeyboardButton("👥 Клиенты", callback_data="clients")],
        [InlineKeyboardButton("📤 Выдать", callback_data="give")],
        [InlineKeyboardButton("🔄 Вернуть", callback_data="return")],
        [InlineKeyboardButton("📝 История", callback_data="history")],
        [InlineKeyboardButton("⏰ Напоминание", callback_data="remind")],
    ]
    if is_admin:
        keyboard.append([InlineKeyboardButton("⚙️ Админ панель", callback_data="admin")])
    return InlineKeyboardMarkup(keyboard)


def get_back_keyboard():
    return InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Главное меню", callback_data="main_menu")]])


def get_date_keyboard():
    keyboard = [
        [InlineKeyboardButton("📅 Сегодня", callback_data="date_today")],
        [InlineKeyboardButton("📅 Завтра", callback_data="date_tomorrow")],
        [InlineKeyboardButton("✏️ Ввести свою дату", callback_data="date_custom")],
        [InlineKeyboardButton("🔙 Отмена", callback_data="main_menu")]
    ]
    return InlineKeyboardMarkup(keyboard)


def get_reminder_datetime_keyboard():
    keyboard = [
        [InlineKeyboardButton("📅 Сегодня в 09:00", callback_data="remind_today_9")],
        [InlineKeyboardButton("📅 Сегодня в 12:00", callback_data="remind_today_12")],
        [InlineKeyboardButton("📅 Сегодня в 15:00", callback_data="remind_today_15")],
        [InlineKeyboardButton("📅 Сегодня в 18:00", callback_data="remind_today_18")],
        [InlineKeyboardButton("📅 Завтра в 09:00", callback_data="remind_tomorrow_9")],
        [InlineKeyboardButton("📅 Завтра в 12:00", callback_data="remind_tomorrow_12")],
        [InlineKeyboardButton("✏️ Своя дата и время", callback_data="remind_custom")],
        [InlineKeyboardButton("🔙 Отмена", callback_data="main_menu")]
    ]
    return InlineKeyboardMarkup(keyboard)


# ========== ОСНОВНЫЕ ОБРАБОТЧИКИ ==========
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    is_admin = user_id in ADMIN_IDS

    if update.message:
        await update.message.reply_text(
            "🏭 *Учёт оборудования*\n\nВыберите действие:",
            parse_mode="Markdown",
            reply_markup=get_main_keyboard(is_admin)
        )
    elif update.callback_query:
        await update.callback_query.edit_message_text(
            "🏭 *Учёт оборудования*\n\nВыберите действие:",
            parse_mode="Markdown",
            reply_markup=get_main_keyboard(is_admin)
        )


async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    user_id = update.effective_user.id
    is_admin = user_id in ADMIN_IDS

    if data == "main_menu":
        await start(update, context)
        return

    # ОСТАТКИ
    if data == "stock":
        items = get_items()
        if not items:
            await query.edit_message_text("📭 Склад пуст.", reply_markup=get_back_keyboard())
            return
        msg = "📦 *Остатки:*\n\n"
        for _, name, qty in items:
            msg += f"• *{name}*: {qty} шт.\n"
        await query.edit_message_text(msg, parse_mode="Markdown", reply_markup=get_back_keyboard())
        return

    # ДОБАВИТЬ ОБОРУДОВАНИЕ
    if data == "add_item":
        if not is_admin:
            await query.edit_message_text("❌ Только администратор", reply_markup=get_back_keyboard())
            return
        context.user_data['action'] = 'add_item_name'
        await query.edit_message_text("➕ *Введите название оборудования:*", parse_mode="Markdown",
                                      reply_markup=InlineKeyboardMarkup(
                                          [[InlineKeyboardButton("🔙 Отмена", callback_data="main_menu")]]))
        return

    # КЛИЕНТЫ
    if data == "clients":
        if not is_admin:
            await query.edit_message_text("❌ Только администратор", reply_markup=get_back_keyboard())
            return

        clients = get_clients()
        if not clients:
            keyboard = [[InlineKeyboardButton("➕ Добавить клиента", callback_data="add_client")]]
            keyboard.append([InlineKeyboardButton("🔙 Назад", callback_data="main_menu")])
            await query.edit_message_text("👥 *Список клиентов пуст*\n\nНажмите 'Добавить клиента'",
                                          parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard))
            return

        keyboard = []
        for c_id, name, phone in clients:
            phone_text = f" ({phone})" if phone else ""
            keyboard.append([InlineKeyboardButton(f"👤 {name}{phone_text}", callback_data=f"client_{c_id}")])
        keyboard.append([InlineKeyboardButton("➕ Добавить клиента", callback_data="add_client")])
        keyboard.append([InlineKeyboardButton("🔙 Назад", callback_data="main_menu")])

        await query.edit_message_text("👥 *Список клиентов:*\n\nВыберите клиента для просмотра или добавьте нового:",
                                      parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard))
        return

    # ДОБАВИТЬ КЛИЕНТА
    if data == "add_client":
        context.user_data['action'] = 'add_client_name'
        await query.edit_message_text("👤 *Введите имя клиента:*", parse_mode="Markdown",
                                      reply_markup=InlineKeyboardMarkup(
                                          [[InlineKeyboardButton("🔙 Отмена", callback_data="clients")]]))
        return

    # ПРОСМОТР КЛИЕНТА
    if data.startswith("client_"):
        client_id = int(data.split("_")[1])
        conn = sqlite3.connect('equipment.db')
        cur = conn.cursor()
        cur.execute("SELECT name, phone FROM clients WHERE id = ?", (client_id,))
        name, phone = cur.fetchone()
        conn.close()

        phone_text = f"\n📞 Телефон: {phone}" if phone else ""
        keyboard = [
            [InlineKeyboardButton("✏️ Редактировать телефон", callback_data=f"edit_client_{client_id}")],
            [InlineKeyboardButton("❌ Удалить", callback_data=f"delete_client_{client_id}")],
            [InlineKeyboardButton("🔙 Назад к списку", callback_data="clients")]
        ]
        await query.edit_message_text(f"👤 *{name}*{phone_text}", parse_mode="Markdown",
                                      reply_markup=InlineKeyboardMarkup(keyboard))
        return

    # РЕДАКТИРОВАТЬ КЛИЕНТА
    if data.startswith("edit_client_"):
        client_id = int(data.split("_")[2])
        context.user_data['edit_client_id'] = client_id
        context.user_data['action'] = 'edit_client_phone'
        await query.edit_message_text("✏️ *Введите новый телефон клиента:*\n(или отправьте '-' чтобы очистить)",
                                      parse_mode="Markdown",
                                      reply_markup=InlineKeyboardMarkup(
                                          [[InlineKeyboardButton("🔙 Отмена", callback_data="clients")]]))
        return

    # УДАЛИТЬ КЛИЕНТА
    if data.startswith("delete_client_"):
        client_id = int(data.split("_")[2])
        delete_client(client_id)
        await query.edit_message_text("✅ Клиент удалён", reply_markup=get_back_keyboard())
        return

    # ВЫДАТЬ
    if data == "give":
        items = get_items()
        available = [(id, name, qty) for id, name, qty in items if qty > 0]
        if not available:
            await query.edit_message_text("❌ Нет доступного оборудования", reply_markup=get_back_keyboard())
            return

        context.user_data['give_step'] = 'select_item'
        keyboard = [[InlineKeyboardButton(f"{name} ({qty} шт.)", callback_data=f"give_item_{id}_{name}")] for
                    id, name, qty in available]
        keyboard.append([InlineKeyboardButton("🔙 Назад", callback_data="main_menu")])
        await query.edit_message_text("📤 *Выберите оборудование:*", parse_mode="Markdown",
                                      reply_markup=InlineKeyboardMarkup(keyboard))
        return

    # ВЫБОР ОБОРУДОВАНИЯ ДЛЯ ВЫДАЧИ
    if data.startswith("give_item_"):
        parts = data.split("_")
        item_id = parts[2]
        item_name = parts[3]
        context.user_data['give_item_id'] = item_id
        context.user_data['give_item_name'] = item_name
        context.user_data['give_step'] = 'select_client'

        clients = get_clients()
        if not clients:
            keyboard = [[InlineKeyboardButton("➕ Сначала добавьте клиента", callback_data="add_client")]]
            keyboard.append([InlineKeyboardButton("🔙 Назад", callback_data="give")])
            await query.edit_message_text("❌ *Нет клиентов!*\n\nДобавьте клиента перед выдачей.",
                                          parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard))
            return

        keyboard = [[InlineKeyboardButton(f"👤 {name}", callback_data=f"give_client_{c_id}_{name}")] for c_id, name, _ in
                    clients]
        keyboard.append([InlineKeyboardButton("🔙 Назад", callback_data="give")])
        await query.edit_message_text(f"📦 *{item_name}*\n\n👥 *Выберите клиента:*", parse_mode="Markdown",
                                      reply_markup=InlineKeyboardMarkup(keyboard))
        return

    # ВЫБОР КЛИЕНТА ДЛЯ ВЫДАЧИ
    if data.startswith("give_client_"):
        parts = data.split("_")
        client_id = parts[2]
        client_name = parts[3]
        context.user_data['give_client_id'] = client_id
        context.user_data['give_client_name'] = client_name
        context.user_data['give_step'] = 'select_date'

        await query.edit_message_text(
            f"📦 *{context.user_data['give_item_name']}*\n👤 *Клиент:* {client_name}\n\n📅 *Выберите дату выдачи:*",
            parse_mode="Markdown", reply_markup=get_date_keyboard())
        return

    # ВЫБОР ДАТЫ ДЛЯ ВЫДАЧИ
    if data.startswith("date_"):
        if data == "date_today":
            date_str = datetime.now().strftime("%Y-%m-%d")
        elif data == "date_tomorrow":
            date_str = (datetime.now().replace(hour=0, minute=0, second=0, microsecond=0) +
                        __import__('datetime').timedelta(days=1)).strftime("%Y-%m-%d")
        elif data == "date_custom":
            context.user_data['give_step'] = 'custom_date'
            await query.edit_message_text("📅 *Введите дату в формате:*\n`ГГГГ-ММ-ДД`\n\nПример: 2025-12-25",
                                          parse_mode="Markdown",
                                          reply_markup=InlineKeyboardMarkup(
                                              [[InlineKeyboardButton("🔙 Отмена", callback_data="give")]]))
            return
        else:
            await query.edit_message_text("❌ Ошибка выбора даты", reply_markup=get_back_keyboard())
            return

        context.user_data['give_date'] = date_str
        context.user_data['give_step'] = 'give_qty'

        await query.edit_message_text(
            f"📦 *{context.user_data['give_item_name']}*\n👤 *Клиент:* {context.user_data['give_client_name']}\n📅 *Дата:* {date_str}\n\n🔢 *Сколько выдать?* (введите число)",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Отмена", callback_data="main_menu")]]))
        return

    # ВЕРНУТЬ
    if data == "return":
        pending = get_pending_returns()
        if not pending:
            await query.edit_message_text("🔄 Нет незакрытых выдач", reply_markup=get_back_keyboard())
            return

        keyboard = []
        for tr_id, item_name, client_name, qty, date in pending:
            keyboard.append([InlineKeyboardButton(f"{item_name} - {qty}шт → {client_name} ({date})",
                                                  callback_data=f"return_sel_{tr_id}")])
        keyboard.append([InlineKeyboardButton("🔙 Назад", callback_data="main_menu")])
        await query.edit_message_text("✅ *Что вернули?*", parse_mode="Markdown",
                                      reply_markup=InlineKeyboardMarkup(keyboard))
        return

    # ПОДТВЕРЖДЕНИЕ ВОЗВРАТА
    if data.startswith("return_sel_"):
        tr_id = data.split("_")[2]
        conn = sqlite3.connect('equipment.db')
        cur = conn.cursor()
        cur.execute("SELECT quantity FROM transactions WHERE id = ?", (tr_id,))
        qty = cur.fetchone()[0]
        conn.close()
        return_item(int(tr_id), qty)
        await query.edit_message_text("✅ *Возврат оформлен!*", parse_mode="Markdown", reply_markup=get_back_keyboard())
        return

    # ИСТОРИЯ
    if data == "history":
        history = get_history()
        if not history:
            await query.edit_message_text("📭 История пуста", reply_markup=get_back_keyboard())
            return
        msg = "📜 *История:*\n\n"
        for item_name, client_name, typ, qty, date, ret_date in history:
            emoji = "📤" if typ == "give" else "🔄"
            status = "✅ Возвращено" if ret_date else "❌ Не возвращено"
            msg += f"{emoji} {date} | {item_name} {qty}шт → {client_name} | {status}\n"
        await query.edit_message_text(msg, parse_mode="Markdown", reply_markup=get_back_keyboard())
        return

    # НАПОМИНАНИЕ
    if data == "remind":
        context.user_data['action'] = 'remind_text'
        await query.edit_message_text("⏰ *Введите текст напоминания:*", parse_mode="Markdown",
                                      reply_markup=InlineKeyboardMarkup(
                                          [[InlineKeyboardButton("🔙 Отмена", callback_data="main_menu")]]))
        return

    # ВЫБОР ДАТЫ ДЛЯ НАПОМИНАНИЯ
    if data.startswith("remind_"):
        if data == "remind_today_9":
            remind_dt = datetime.now().replace(hour=9, minute=0, second=0, microsecond=0)
        elif data == "remind_today_12":
            remind_dt = datetime.now().replace(hour=12, minute=0, second=0, microsecond=0)
        elif data == "remind_today_15":
            remind_dt = datetime.now().replace(hour=15, minute=0, second=0, microsecond=0)
        elif data == "remind_today_18":
            remind_dt = datetime.now().replace(hour=18, minute=0, second=0, microsecond=0)
        elif data == "remind_tomorrow_9":
            remind_dt = (datetime.now().replace(hour=9, minute=0, second=0, microsecond=0) +
                         __import__('datetime').timedelta(days=1))
        elif data == "remind_tomorrow_12":
            remind_dt = (datetime.now().replace(hour=12, minute=0, second=0, microsecond=0) +
                         __import__('datetime').timedelta(days=1))
        elif data == "remind_custom":
            context.user_data['action'] = 'remind_custom_datetime'
            await query.edit_message_text(
                "📅 *Введите дату и время в формате:*\n`ГГГГ-ММ-ДД ЧЧ:ММ`\n\nПример: 2025-12-25 14:30",
                parse_mode="Markdown",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Отмена", callback_data="main_menu")]]))
            return
        else:
            return

        if remind_dt < datetime.now():
            await query.edit_message_text("❌ Нельзя установить напоминание в прошлое!",
                                          reply_markup=get_back_keyboard())
            return

        add_reminder(context.user_data['rem_text'], remind_dt.strftime("%Y-%m-%d %H:%M"))

        # Показываем подтверждение
        await query.edit_message_text(
            f"✅ *Напоминание установлено!*\n\n📝 {context.user_data['rem_text']}\n⏰ {remind_dt.strftime('%d.%m.%Y в %H:%M')}",
            parse_mode="Markdown"
        )

        # Возвращаемся в главное меню
        await start(update, context)
        context.user_data.clear()
        return

    # АДМИНКА
    if data == "admin" and is_admin:
        keyboard = [
            [InlineKeyboardButton("✏️ Изменить кол-во", callback_data="admin_edit")],
            [InlineKeyboardButton("❌ Удалить оборудование", callback_data="admin_delete")],
            [InlineKeyboardButton("🔙 Назад", callback_data="main_menu")]
        ]
        await query.edit_message_text("⚙️ *Панель администратора*", parse_mode="Markdown",
                                      reply_markup=InlineKeyboardMarkup(keyboard))
        return

    # АДМИН: ИЗМЕНИТЬ КОЛИЧЕСТВО
    if data == "admin_edit":
        items = get_items()
        if not items:
            await query.edit_message_text("Нет оборудования", reply_markup=get_back_keyboard())
            return
        keyboard = [[InlineKeyboardButton(f"{name} ({qty} шт.)", callback_data=f"edit_sel_{id}_{name}")] for
                    id, name, qty in items]
        keyboard.append([InlineKeyboardButton("🔙 Назад", callback_data="admin")])
        await query.edit_message_text("✏️ *Выберите оборудование:*", parse_mode="Markdown",
                                      reply_markup=InlineKeyboardMarkup(keyboard))
        return

    # ВЫБОР ДЛЯ РЕДАКТИРОВАНИЯ
    if data.startswith("edit_sel_"):
        parts = data.split("_")
        context.user_data['edit_id'] = parts[2]
        context.user_data['edit_name'] = parts[3]
        context.user_data['action'] = 'edit_qty'
        await query.edit_message_text(f"📦 *{parts[3]}*\n\nНовое количество (+5, -3, 20):", parse_mode="Markdown",
                                      reply_markup=InlineKeyboardMarkup(
                                          [[InlineKeyboardButton("🔙 Отмена", callback_data="admin")]]))
        return

    # АДМИН: УДАЛИТЬ
    if data == "admin_delete":
        items = get_items()
        if not items:
            await query.edit_message_text("Нет оборудования", reply_markup=get_back_keyboard())
            return
        keyboard = [[InlineKeyboardButton(f"❌ {name}", callback_data=f"delete_sel_{id}_{name}")] for id, name, _ in
                    items]
        keyboard.append([InlineKeyboardButton("🔙 Назад", callback_data="admin")])
        await query.edit_message_text("⚠️ *Выберите для удаления:*", parse_mode="Markdown",
                                      reply_markup=InlineKeyboardMarkup(keyboard))
        return

    # ПОДТВЕРЖДЕНИЕ УДАЛЕНИЯ
    if data.startswith("delete_sel_"):
        parts = data.split("_")
        delete_item(int(parts[2]))
        await query.edit_message_text(f"❌ *{parts[3]}* удалено", parse_mode="Markdown",
                                      reply_markup=get_back_keyboard())
        return


# ========== ТЕКСТОВЫЕ СООБЩЕНИЯ ==========
async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    action = context.user_data.get('action')
    user_id = update.effective_user.id
    is_admin = user_id in ADMIN_IDS

    # ДОБАВЛЕНИЕ ОБОРУДОВАНИЯ
    if action == 'add_item_name':
        context.user_data['new_item_name'] = text
        context.user_data['action'] = 'add_item_qty'
        await update.message.reply_text("🔢 *Введите количество:*", parse_mode="Markdown")
        return

    if action == 'add_item_qty':
        try:
            qty = int(text)
            if add_item(context.user_data['new_item_name'], qty):
                await update.message.reply_text(f"✅ *{context.user_data['new_item_name']}* добавлено ({qty} шт.)",
                                                parse_mode="Markdown", reply_markup=get_main_keyboard(is_admin))
            else:
                await update.message.reply_text("❌ Такое оборудование уже есть",
                                                reply_markup=get_main_keyboard(is_admin))
        except:
            await update.message.reply_text("❌ Введите число", reply_markup=get_main_keyboard(is_admin))
        context.user_data.clear()
        return

    # ДОБАВЛЕНИЕ КЛИЕНТА
    if action == 'add_client_name':
        client_name = text
        context.user_data['new_client_name'] = client_name
        context.user_data['action'] = 'add_client_phone'
        await update.message.reply_text("📞 *Введите телефон клиента* (или отправьте '-' чтобы пропустить):",
                                        parse_mode="Markdown")
        return

    if action == 'add_client_phone':
        phone = "" if text == "-" else text
        if add_client(context.user_data['new_client_name'], phone):
            await update.message.reply_text(f"✅ *{context.user_data['new_client_name']}* добавлен в список клиентов",
                                            parse_mode="Markdown", reply_markup=get_main_keyboard(is_admin))
        else:
            await update.message.reply_text("❌ Ошибка при добавлении", reply_markup=get_main_keyboard(is_admin))
        context.user_data.clear()
        return

    # РЕДАКТИРОВАНИЕ ТЕЛЕФОНА КЛИЕНТА
    if action == 'edit_client_phone':
        phone = "" if text == "-" else text
        update_client_phone(context.user_data['edit_client_id'], phone)
        await update.message.reply_text(f"✅ Телефон обновлён", parse_mode="Markdown",
                                        reply_markup=get_main_keyboard(is_admin))
        context.user_data.clear()
        return

    # АДМИН: ИЗМЕНЕНИЕ КОЛИЧЕСТВА
    if action == 'edit_qty':
        try:
            text = text.strip()
            conn = sqlite3.connect('equipment.db')
            cur = conn.cursor()
            cur.execute("SELECT total_quantity FROM items WHERE id = ?", (int(context.user_data['edit_id']),))
            old_qty = cur.fetchone()[0]
            conn.close()

            if text.startswith('+'):
                new_qty = old_qty + int(text[1:])
            elif text.startswith('-'):
                new_qty = old_qty - int(text[1:])
            else:
                new_qty = int(text)

            if new_qty < 0:
                await update.message.reply_text("❌ Не может быть отрицательным")
                return

            update_quantity(int(context.user_data['edit_id']), new_qty)
            await update.message.reply_text(f"✅ *{context.user_data['edit_name']}*: {old_qty} → {new_qty} шт.",
                                            parse_mode="Markdown", reply_markup=get_main_keyboard(is_admin))
        except:
            await update.message.reply_text("❌ Ошибка! Пример: +5, -3, 20")
        context.user_data.clear()
        return

    # ВЫДАЧА
    if context.user_data.get('give_step') == 'custom_date':
        try:
            datetime.strptime(text, "%Y-%m-%d")
            context.user_data['give_date'] = text
            context.user_data['give_step'] = 'give_qty'

            await update.message.reply_text(
                f"📦 *{context.user_data['give_item_name']}*\n👤 *Клиент:* {context.user_data['give_client_name']}\n📅 *Дата:* {text}\n\n🔢 *Сколько выдать?* (введите число)",
                parse_mode="Markdown",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Отмена", callback_data="main_menu")]]))
        except:
            await update.message.reply_text("❌ Неверный формат! Используйте ГГГГ-ММ-ДД",
                                            reply_markup=get_back_keyboard())
        return

    if context.user_data.get('give_step') == 'give_qty':
        try:
            qty = int(text)
            if qty <= 0:
                await update.message.reply_text("❌ Введите положительное число")
                return

            item_id = int(context.user_data['give_item_id'])
            client_id = int(context.user_data['give_client_id'])
            client_name = context.user_data['give_client_name']
            item_name = context.user_data['give_item_name']
            date_str = context.user_data['give_date']

            conn = sqlite3.connect('equipment.db')
            cur = conn.cursor()
            cur.execute("SELECT total_quantity FROM items WHERE id = ?", (item_id,))
            available = cur.fetchone()[0]
            conn.close()

            if qty > available:
                await update.message.reply_text(f"❌ Недостаточно! В наличии {available} шт.")
                return

            new_qty = give_item(item_id, client_id, qty, date_str)

            await update.message.reply_text(
                f"✅ *Выдано {qty} шт. {item_name}*\n"
                f"👤 Клиент: {client_name}\n"
                f"📅 Дата выдачи: {date_str}\n"
                f"📦 Остаток: {new_qty} шт.",
                parse_mode="Markdown",
                reply_markup=get_main_keyboard(is_admin)
            )
        except Exception as e:
            await update.message.reply_text(f"❌ Ошибка: {e}")
        context.user_data.clear()
        return

    # НАПОМИНАНИЕ
    if action == 'remind_text':
        context.user_data['rem_text'] = text
        await update.message.reply_text("⏰ *Выберите дату и время напоминания:*",
                                        parse_mode="Markdown", reply_markup=get_reminder_datetime_keyboard())
        return

    if action == 'remind_custom_datetime':
        try:
            remind_dt = datetime.strptime(text, "%Y-%m-%d %H:%M")
            if remind_dt < datetime.now():
                await update.message.reply_text("❌ Нельзя установить напоминание в прошлое!",
                                                reply_markup=get_back_keyboard())
                return

            add_reminder(context.user_data['rem_text'], remind_dt.strftime("%Y-%m-%d %H:%M"))
            await update.message.reply_text(
                f"✅ *Напоминание установлено!*\n\n📝 {context.user_data['rem_text']}\n⏰ {remind_dt.strftime('%d.%m.%Y в %H:%M')}",
                parse_mode="Markdown"
            )
            # Возвращаемся в главное меню
            await start(update, context)
        except:
            await update.message.reply_text(
                "❌ Неверный формат! Используйте: ГГГГ-ММ-ДД ЧЧ:ММ\nПример: 2025-12-25 14:30",
                reply_markup=get_back_keyboard())
        context.user_data.clear()
        return


# ========== ФОНОВАЯ ПРОВЕРКА НАПОМИНАНИЙ ==========
async def check_reminders(app: Application):
    """Проверяет каждую минуту, не пора ли отправить напоминание"""
    while True:
        try:
            reminders = get_reminders_to_send()
            for rem_id, text, remind_dt in reminders:
                for admin_id in ADMIN_IDS:
                    try:
                        await app.bot.send_message(
                            chat_id=admin_id,
                            text=f"⏰ *НАПОМИНАНИЕ!*\n\n📝 {text}\n📅 {remind_dt}",
                            parse_mode="Markdown"
                        )
                    except:
                        pass
                mark_reminder_done(rem_id)
                print(f"Отправлено напоминание: {text}")
        except Exception as e:
            print(f"Ошибка при проверке напоминаний: {e}")
        await asyncio.sleep(60)  # Проверяем каждую минуту


# ========== ЗАПУСК ==========
def main():
    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler))

    # Запускаем фоновую задачу для напоминаний
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    loop.create_task(check_reminders(app))

    print("✅ Бот запущен!")
    print("⏰ Напоминания проверяются каждую минуту")
    app.run_polling()


if __name__ == "__main__":
    main()