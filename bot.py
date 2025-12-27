import telebot
from telebot import types
import sqlite3
import random
from config import TOKEN

bot = telebot.TeleBot(TOKEN)

# БД без городов
def init_db():
    conn = sqlite3.connect('cyprus_dating.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users 
                 (user_id INTEGER PRIMARY KEY, name TEXT,
                  gender TEXT, seeking TEXT, age_group TEXT,
                  photo TEXT, likes TEXT)''')
    conn.commit()
    conn.close()
init_db()

GENDERS = ["Мужчина", "Женщина"]
AGE_GROUPS = ["10-12", "12-14", "14-16", "16-18", "18+"]

user_data = {}

def gender_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=True)
    for g in GENDERS:
        markup.add(types.KeyboardButton(g))
    return markup

def age_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=True)
    for a in AGE_GROUPS:
        markup.add(types.KeyboardButton(a))
    return markup

@bot.message_handler(commands=['start'])
def start(message):
    bot.send_message(
        message.chat.id,
        "💕 Добро пожаловать в знакомства!\n"
        "Сначала выбери свой пол.",
        reply_markup=gender_keyboard()
    )

# Шаг 1: свой пол
@bot.message_handler(func=lambda m: m.from_user.id not in user_data and m.text in GENDERS)
def set_gender(message):
    uid = message.from_user.id
    user_data[uid] = {'gender': message.text, 'step': 'name'}
    bot.send_message(message.chat.id, "👤 Введи своё имя:")

# Остальные шаги анкеты
@bot.message_handler(func=lambda m: m.from_user.id in user_data)
def profile_steps(message):
    uid = message.from_user.id
    data = user_data[uid]

    if data['step'] == 'name':
        data['name'] = message.text
        data['step'] = 'age_group'
        bot.send_message(message.chat.id, "📅 Выбери свой возраст:", reply_markup=age_keyboard())

    elif data['step'] == 'age_group' and message.text in AGE_GROUPS:
        data['age_group'] = message.text
        data['step'] = 'seeking_gender'
        bot.send_message(message.chat.id, "🔍 Кого ищешь по полу?", reply_markup=gender_keyboard())

    elif data['step'] == 'seeking_gender' and message.text in GENDERS:
        data['seeking'] = message.text
        data['step'] = 'photo'
        markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
        markup.add(types.KeyboardButton("📸 Фото"), types.KeyboardButton("⏭️ Без фото"))
        bot.send_message(message.chat.id, "📸 Отправь своё фото или пропусти:", reply_markup=markup)

    elif data['step'] == 'photo':
        if message.text == "⏭️ Без фото":
            save_profile(uid, data)
            del user_data[uid]
            show_menu(message)
        elif message.photo:
            data['photo'] = message.photo[-1].file_id
            save_profile(uid, data)
            del user_data[uid]
            show_menu(message)
        else:
            bot.send_message(message.chat.id, "Отправь фото или нажми '⏭️ Без фото'.")

def save_profile(uid, data):
    conn = sqlite3.connect('cyprus_dating.db')
    c = conn.cursor()
    c.execute(
        '''INSERT OR REPLACE INTO users
           (user_id, name, gender, seeking, age_group, photo, likes)
           VALUES (?, ?, ?, ?, ?, ?, COALESCE((SELECT likes FROM users WHERE user_id=?),''))
        ''',
        (uid, data['name'], data['gender'], data['seeking'],
         data['age_group'], data.get('photo', ''), uid)
    )
    conn.commit()
    conn.close()

def show_menu(message):
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add("🔍 Поиск")
    bot.send_message(message.chat.id, "✅ Анкета сохранена! Нажми '🔍 Поиск' чтобы искать пару.", reply_markup=markup)

# Поиск: по полу и возрастной группе
@bot.message_handler(func=lambda m: m.text == "🔍 Поиск")
def search(message):
    uid = message.from_user.id
    conn = sqlite3.connect('cyprus_dating.db')
    c = conn.cursor()
    c.execute("SELECT gender, seeking, age_group FROM users WHERE user_id=?", (uid,))
    row = c.fetchone()
    if not row:
        bot.send_message(message.chat.id, "Сначала заполни анкету, введи /start.")
        conn.close()
        return

    my_gender, my_seeking, my_age_group = row
    c.execute(
        '''SELECT user_id, name, gender, age_group, photo
           FROM users
           WHERE user_id != ?
             AND gender = ?
             AND seeking = ?
             AND age_group = ?''',
        (uid, my_seeking, my_gender, my_age_group)
    )
    candidates = c.fetchall()
    conn.close()

    if not candidates:
        bot.send_message(message.chat.id, "😔 Пока нет подходящих анкет. Попробуй позже.")
        return

    candidate = random.choice(candidates)
    cid, name, gender, age_group, photo = candidate

    markup = types.InlineKeyboardMarkup()
    markup.add(
        types.InlineKeyboardButton("❤️ Лайк", callback_data=f"like_{cid}"),
        types.InlineKeyboardButton("❌ Пропустить", callback_data=f"skip_{cid}")
    )

    text = f"👤 {name}\nПол: {gender}\nВозраст: {age_group}"
    if photo:
        bot.send_photo(message.chat.id, photo, caption=text, reply_markup=markup)
    else:
        bot.send_message(message.chat.id, text, reply_markup=markup)

@bot.callback_query_handler(func=lambda call: True)
def like_handler(call):
    action, target_id = call.data.split('_')
    uid = call.from_user.id
    target_id = int(target_id)

    if action == "skip":
        bot.answer_callback_query(call.id, "Пропущено")
        return

    conn = sqlite3.connect('cyprus_dating.db')
    c = conn.cursor()

    # мои лайки
    c.execute("SELECT likes FROM users WHERE user_id=?", (uid,))
    row = c.fetchone()
    my_likes = row[0] if row and row[0] else ""
    if str(target_id) not in my_likes.split(','):
        my_likes = (my_likes + ',' + str(target_id)).strip(',')

    c.execute("UPDATE users SET likes=? WHERE user_id=?", (my_likes, uid))

    # лайки другого
    c.execute("SELECT likes FROM users WHERE user_id=?", (target_id,))
    row = c.fetchone()
    target_likes = row[0] if row and row[0] else ""

    conn.commit()
    conn.close()

    if str(uid) in target_likes.split(','):
        bot.send_message(call.message.chat.id, "🔥 У вас взаимный лайк!")
        try:
            bot.send_message(target_id, "🔥 У вас новый взаимный лайк!")
        except:
            pass
    else:
        bot.send_message(call.message.chat.id, "❤️ Лайк отправлен!")

    bot.answer_callback_query(call.id)

print("Бот знакомств запущен!")
bot.polling(none_stop=True)
