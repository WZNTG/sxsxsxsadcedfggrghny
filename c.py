import asyncio
import sqlite3
import random
import time
from aiogram import Bot, Dispatcher, types, F, html
from aiogram.enums import ChatType, ParseMode
from aiogram.client.default import DefaultBotProperties

# --- КОНФИГ ---
TOKEN = "8542233717:AAEfuFgvdkHLRDMshwzWq885r2dECOiYW0s"
ADMIN_ID = 5394084759
CHANNEL_TAG = "@chaihanabotptom"

# Инициализация бота с учетом новых правил DefaultBotProperties
bot = Bot(
    token=TOKEN, 
    default=DefaultBotProperties(parse_mode=ParseMode.HTML)
)
dp = Dispatcher()

# Рекламная подпись с шуткой про Даниила
AD_TEXT = f"\n\n📢 {CHANNEL_TAG} — там будут промокоды, важная информация и какой-то Даниил Родионов."

# --- БАЗА ДАННЫХ ---
def db_query(sql, params=(), fetchall=False, commit=False):
    # Если база на хостинге слетает, убедись, что путь ведет в постоянную папку
    with sqlite3.connect('chaihana.db') as conn:
        cursor = conn.cursor()
        cursor.execute(sql, params)
        if commit: conn.commit()
        if fetchall: return cursor.fetchall()
        return cursor.fetchone()

def init_db():
    db_query('''CREATE TABLE IF NOT EXISTS users 
                (user_id INTEGER, chat_id INTEGER, name TEXT, score INTEGER DEFAULT 0, last INTEGER DEFAULT 0,
                PRIMARY KEY (user_id, chat_id))''', commit=True)
    db_query('''CREATE TABLE IF NOT EXISTS promos 
                (code TEXT PRIMARY KEY, min_val INTEGER, max_val INTEGER, uses INTEGER)''', commit=True)
    db_query('''CREATE TABLE IF NOT EXISTS used_promos 
                (user_id INTEGER, code TEXT, PRIMARY KEY (user_id, code))''', commit=True)

def get_user_rank(user_id, chat_id):
    results = db_query("SELECT user_id FROM users WHERE chat_id = ? ORDER BY score DESC", (chat_id,), fetchall=True)
    for index, row in enumerate(results, 1):
        if row[0] == user_id: return index
    return 1

def get_time_left(seconds):
    hours = seconds // 3600
    minutes = (seconds % 3600) // 60
    secs = seconds % 60
    return f"{hours}ч. {minutes}м. {secs}с."

# --- ОБРАБОТЧИК ---

@dp.message(F.text)
async def handle_all_messages(msg: types.Message):
    text = msg.text.lower().strip()
    user_id = msg.from_user.id
    chat_id = msg.chat.id
    # Ссылка на профиль (кликабельный тег)
    user_link = f'<a href="tg://user?id={user_id}">{html.quote(msg.from_user.full_name)}</a>'

    # 1. КОМАНДА: ЧАЙХАНА
    if text == "чайхана":
        if msg.chat.type == ChatType.PRIVATE:
            return await msg.answer("🏮 Команда работает только в чатах!")

        user = db_query("SELECT score, last FROM users WHERE user_id = ? AND chat_id = ?", (user_id, chat_id))
        now = int(time.time())
        WAIT_TIME = 10800 # 3 часа

        if user and now - user[1] < WAIT_TIME:
            time_left = WAIT_TIME - (now - user[1])
            return await msg.reply(f"Следующая попытка через {get_time_left(time_left)}." + AD_TEXT)

        change = random.choice([i for i in range(-5, 11) if i != 0])
        current_score = user[0] if user else 0
        new_score = current_score + change
        
        db_query("INSERT OR REPLACE INTO users VALUES (?, ?, ?, ?, ?)", 
                 (user_id, chat_id, msg.from_user.full_name, new_score, now), commit=True)
        
        rank = get_user_rank(user_id, chat_id)
        word = "выросла" if change > 0 else "упала"
        
        res_text = (
            f"{user_link}, твоя преданность чайхане {word} на {abs(change)} очков.\n"
            f"Теперь она равна {new_score} очков.\n"
            f"Ты занимаешь {rank} место в топе\n"
            f"Следующая попытка через 3 часа!"
        )
        await msg.answer(res_text + AD_TEXT)

    # 2. КОМАНДА: ТОП (С ПРОПУСКАМИ И ССЫЛКАМИ)
    elif text == "топ":
        if msg.chat.type == ChatType.PRIVATE:
            return await msg.answer("📊 Топ доступен только в чатах.")
        
        top = db_query("SELECT user_id, name, score FROM users WHERE chat_id = ? ORDER BY score DESC LIMIT 10", (chat_id,), fetchall=True)
        if not top: return await msg.answer("📋 Топ пуст.")
        
        res = "<b>🏆 Топ чата:</b>\n\n"
        items = []
        for i, (u_id, n, s) in enumerate(top, 1):
            link = f'<a href="tg://user?id={u_id}">{html.quote(n)}</a>'
            items.append(f"{i}. {link} — {s}")
        
        res += "\n\n".join(items) # Двойной перенос строки
        await msg.answer(res + AD_TEXT)

    # 3. КОМАНДА: ЮЗАТЬ (В ЛС)
    elif text.startswith("юзать"):
        if msg.chat.type != ChatType.PRIVATE:
            try: await msg.delete()
            except: pass
            return await msg.answer(f"{user_link}, активация только в ЛС!")

        try:
            code = msg.text.split()[1]
            already = db_query("SELECT 1 FROM used_promos WHERE user_id = ? AND code = ?", (user_id, code))
            if already: return await msg.answer("❌ Ты уже активировал этот код!")

            p = db_query("SELECT min_val, max_val, uses FROM promos WHERE code = ?", (code,))
            if p and p[2] > 0:
                bonus = random.randint(p[0], p[1])
                db_query("UPDATE promos SET uses = uses - 1 WHERE code = ?", (code,), commit=True)
                db_query("INSERT INTO used_promos VALUES (?, ?)", (user_id, code), commit=True)
                db_query("UPDATE users SET score = score + ? WHERE user_id = ?", (bonus, user_id), commit=True)
                
                msg_gift = f"🎁 Тебе выпало <b>{bonus}</b> очков!" if bonus > 0 else f"💀 Промокод отнял у тебя <b>{abs(bonus)}</b> очков!"
                await msg.answer(msg_gift + AD_TEXT)
            else:
                await msg.answer("🚫 Код не найден.")
        except: pass

    # 4. АДМИН: ПРОМИК (С КАНАЛОМ)
    elif text.startswith("промик") and user_id == ADMIN_ID:
        try:
            _, code, min_v, max_v, count = msg.text.split()
            db_query("INSERT OR REPLACE INTO promos VALUES (?, ?, ?, ?)", (code, int(min_v), int(max_v), int(count)), commit=True)
            
            ptype = "💎 Фиксированный" if min_v == max_v else f"🎰 Рандомный (от {min_v} до {max_v})"
            channel_msg = (
                f"🌟 <b>НОВЫЙ ПРОМОКОД!</b>\n"
                f"──────────────────\n"
                f"🎫 Код: <code>{code}</code>\n"
                f"🎁 Тип: {ptype}\n"
                f"👥 Кол-во активаций: {count}\n"
                f"──────────────────\n"
                f"👉 Активировать в ЛС бота!"
            )
            await bot.send_message(CHANNEL_TAG, channel_msg)
            await msg.answer(f"✅ Код <code>{code}</code> опубликован в канале.")
        except:
            await msg.answer("Формат: промик КОД МИН МАКС КОЛВО")

    # 5. АДМИН: СП (СКРЫТЫЙ)
    elif text.startswith("сп") and user_id == ADMIN_ID:
        try:
            _, code, min_v, max_v, count = msg.text.split()
            db_query("INSERT OR REPLACE INTO promos VALUES (?, ?, ?, ?)", (code, int(min_v), int(max_v), int(count)), commit=True)
            await msg.answer(f"🤫 Скрытый код <code>{code}</code> создан.")
        except: pass

    # 6. КОМАНДЫ
    elif text in ["помощь", "команды"]:
        help_text = (
            "<b>📜 КОМАНДЫ БОТА:</b>\n\n"
            "🎮 <b>В чатах:</b>\n"
            "• <code>чайхана</code> — играть (раз в 3 часа)\n"
            "• <code>топ</code> — лидеры чата\n\n"
            "👤 <b>В ЛС:</b>\n"
            "• <code>юзать [код]</code> — получить бонус\n\n"
            "👑 <b>Админ:</b>\n"
            "• <code>промик [код] [мин] [макс] [колво]</code>\n"
            "• <code>сп [код] [мин] [макс] [колво]</code>"
        )
        await msg.answer(help_text + AD_TEXT)

async def main():
    init_db()
    print("Чайхана запущена!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())