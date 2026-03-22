import telebot
import sqlite3
import os
import uuid
import subprocess
import re
import random
import string
from datetime import datetime
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton, InputMediaPhoto

TOKEN = "8686875801:AAHoVTjCzM0n6yfW2-f008vKUPco5KrH0NM"
ADMIN_ID = 5437842780
CHANNEL_ID = "@EmojiCreationChannel"
CHANNEL_LINK = "https://t.me/EmojiCreationChannel"
bot = telebot.TeleBot(TOKEN)

conn = sqlite3.connect('passport_bot.db', check_same_thread=False)
c = conn.cursor()
c.execute('''CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    username TEXT,
    balance INTEGER DEFAULT 0,
    stars INTEGER DEFAULT 0,
    created_at TEXT
)''')
c.execute('''CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    text TEXT,
    pack_name TEXT,
    created_at TEXT
)''')
c.execute('''CREATE TABLE IF NOT EXISTS promo_codes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT UNIQUE,
    amount INTEGER,
    max_uses INTEGER,
    used_count INTEGER DEFAULT 0,
    created_by INTEGER,
    created_at TEXT
)''')
c.execute('''CREATE TABLE IF NOT EXISTS promo_uses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    promo_id INTEGER,
    user_id INTEGER,
    used_at TEXT
)''')
conn.commit()

def migrate_database():
    try:
        c.execute("SELECT balance FROM users LIMIT 1")
    except sqlite3.OperationalError:
        c.execute("ALTER TABLE users ADD COLUMN balance INTEGER DEFAULT 0")
    try:
        c.execute("SELECT stars FROM users LIMIT 1")
    except sqlite3.OperationalError:
        c.execute("ALTER TABLE users ADD COLUMN stars INTEGER DEFAULT 0")
    conn.commit()

migrate_database()

TEMPLATE_VIDEO = "passport_template.mp4"
LOGO_IMAGE = "logo.png"

def create_user(user_id, username):
    c.execute("INSERT OR IGNORE INTO users (user_id, username, created_at) VALUES (?, ?, ?)",
              (user_id, username, datetime.now().isoformat()))
    conn.commit()

def is_subscribed(user_id):
    if user_id == ADMIN_ID:
        return True
    try:
        member = bot.get_chat_member(CHANNEL_ID, user_id)
        return member.status in ["member", "administrator", "creator"]
    except:
        return False

def get_balance(user_id):
    c.execute("SELECT balance FROM users WHERE user_id=?", (user_id,))
    r = c.fetchone()
    return r[0] if r else 0

def update_balance(user_id, amount):
    c.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (amount, user_id))
    conn.commit()

def get_stars(user_id):
    c.execute("SELECT stars FROM users WHERE user_id=?", (user_id,))
    r = c.fetchone()
    return r[0] if r else 0

def add_stars(user_id, amount):
    c.execute("UPDATE users SET stars = stars + ? WHERE user_id=?", (amount, user_id))
    conn.commit()

def save_order(user_id, text, pack_name):
    c.execute("INSERT INTO orders (user_id, text, pack_name, created_at) VALUES (?, ?, ?, ?)",
              (user_id, text, pack_name, datetime.now().isoformat()))
    conn.commit()

def create_promo_code(amount, max_uses, created_by):
    code = ''.join(random.choices(string.ascii_uppercase + string.digits, k=12))
    c.execute("INSERT INTO promo_codes (code, amount, max_uses, created_by, created_at) VALUES (?, ?, ?, ?, ?)",
              (code, amount, max_uses, created_by, datetime.now().isoformat()))
    conn.commit()
    return code

def use_promo_code(code, user_id):
    c.execute("SELECT id, amount, max_uses, used_count FROM promo_codes WHERE code=?", (code,))
    r = c.fetchone()
    if not r:
        return None, "Promo code not found"
    promo_id, amount, max_uses, used_count = r
    if used_count >= max_uses:
        return None, "Promo code expired"
    c.execute("SELECT COUNT(*) FROM promo_uses WHERE promo_id=? AND user_id=?", (promo_id, user_id))
    if c.fetchone()[0] > 0:
        return None, "You already used this promo code"
    c.execute("UPDATE promo_codes SET used_count = used_count + 1 WHERE id=?", (promo_id,))
    c.execute("INSERT INTO promo_uses (promo_id, user_id, used_at) VALUES (?, ?, ?)",
              (promo_id, user_id, datetime.now().isoformat()))
    update_balance(user_id, amount)
    conn.commit()
    return amount, f"Activated {amount}₽"

def generate_animated_gif(text, output_file):
    try:
        from PIL import Image, ImageDraw, ImageFont
        temp_text_file = f"temp_text_{uuid.uuid4()}.png"
        temp_video_with_text = f"temp_video_{uuid.uuid4()}.mp4"

        probe = subprocess.run(
            ['ffprobe', '-v', 'error', '-select_streams', 'v:0',
             '-show_entries', 'stream=width,height', '-of', 'csv=p=0', TEMPLATE_VIDEO],
            capture_output=True, text=True, check=True
        )
        width, height = map(int, probe.stdout.strip().split(','))

        img = Image.new('RGBA', (width, height), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        try:
            font = ImageFont.truetype("/system/fonts/NotoSans-Regular.ttf", 36)
        except:
            try:
                font = ImageFont.truetype("arial.ttf", 36)
            except:
                font = ImageFont.load_default()

        bbox = draw.textbbox((0, 0), text, font=font)
        text_width = bbox[2] - bbox[0]
        text_height = bbox[3] - bbox[1]
        x = (width - text_width) // 2
        y = height - text_height - 30
        draw.text((x, y), text, fill="black", font=font)
        img.save(temp_text_file)

        subprocess.run([
            'ffmpeg', '-i', TEMPLATE_VIDEO, '-i', temp_text_file,
            '-filter_complex', f'[0:v][1:v]overlay={x}:{y}:enable=\'between(t,0,10)\'',
            '-c:a', 'copy', '-y', temp_video_with_text
        ], check=True, capture_output=True)

        subprocess.run([
            'ffmpeg', '-i', temp_video_with_text,
            '-vf', 'fps=10,scale=512:-1:flags=lanczos,crop=512:512:0:0',
            '-loop', '0', '-y', output_file
        ], check=True, capture_output=True)

        for f in [temp_text_file, temp_video_with_text]:
            if os.path.exists(f):
                os.remove(f)
        return True
    except Exception as e:
        print(f"GIF error: {e}")
        return False

def send_with_logo(chat_id, text, reply_markup=None):
    if os.path.exists(LOGO_IMAGE):
        bot.send_photo(chat_id, open(LOGO_IMAGE, 'rb'), caption=text, reply_markup=reply_markup)
    else:
        bot.send_message(chat_id, text, reply_markup=reply_markup)

def edit_with_logo(chat_id, message_id, text, reply_markup=None):
    if os.path.exists(LOGO_IMAGE):
        media = InputMediaPhoto(open(LOGO_IMAGE, 'rb'), caption=text)
        bot.edit_message_media(media, chat_id, message_id, reply_markup=reply_markup)
    else:
        bot.edit_message_text(text, chat_id, message_id, reply_markup=reply_markup)

def main_menu(user_id):
    balance = get_balance(user_id)
    stars = get_stars(user_id)
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(
        InlineKeyboardButton("Create Passport", callback_data="create"),
        InlineKeyboardButton(f"{balance}₽ | {stars}⭐", callback_data="balance"),
        InlineKeyboardButton("Promo Code", callback_data="promo"),
        InlineKeyboardButton("Profile", callback_data="profile"),
        InlineKeyboardButton("Top Up", callback_data="topup"),
        InlineKeyboardButton("My Passports", callback_data="my_orders")
    )
    return markup

def back_button():
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("Back to menu", callback_data="main"))
    return markup

@bot.message_handler(commands=['start'])
def start(message):
    uid = message.from_user.id
    uname = message.from_user.username or f"user_{uid}"
    create_user(uid, uname)
    
    if not is_subscribed(uid):
        markup = InlineKeyboardMarkup()
        markup.add(InlineKeyboardButton("Join Channel", url=CHANNEL_LINK))
        markup.add(InlineKeyboardButton("I've joined", callback_data="check_sub"))
        send_with_logo(uid, "Subscribe to our channel first:\n" + CHANNEL_LINK, reply_markup=markup)
        return
    
    send_with_logo(uid, "Create your own animated passport emoji!\n\n1 passport = 50₽\nTop up with stars or promo codes", reply_markup=main_menu(uid))

@bot.callback_query_handler(func=lambda call: True)
def callback(call):
    uid = call.from_user.id
    data = call.data
    
    if data == "check_sub":
        if is_subscribed(uid):
            bot.edit_message_text("Subscription confirmed!", call.message.chat.id, call.message.message_id, reply_markup=main_menu(uid))
        else:
            bot.answer_callback_query(call.id, "Please subscribe first", show_alert=True)
        return

    if not is_subscribed(uid):
        markup = InlineKeyboardMarkup()
        markup.add(InlineKeyboardButton("Join Channel", url=CHANNEL_LINK))
        markup.add(InlineKeyboardButton("I've joined", callback_data="check_sub"))
        bot.edit_message_text("Subscribe to continue:\n" + CHANNEL_LINK, call.message.chat.id, call.message.message_id, reply_markup=markup)
        return

    if data == "main":
        edit_with_logo(call.message.chat.id, call.message.message_id, "Main Menu", reply_markup=main_menu(uid))

    elif data == "create":
        if get_balance(uid) < 50:
            edit_with_logo(call.message.chat.id, call.message.message_id, "Need 50₽. Top up or use promo code.", reply_markup=main_menu(uid))
            return
        edit_with_logo(call.message.chat.id, call.message.message_id, "Enter text (max 15 chars):", reply_markup=back_button())
        bot.register_next_step_handler(call.message, get_text)

    elif data == "promo":
        edit_with_logo(call.message.chat.id, call.message.message_id, "Enter promo code:", reply_markup=back_button())
        bot.register_next_step_handler(call.message, process_promo)

    elif data == "profile":
        balance = get_balance(uid)
        stars = get_stars(uid)
        orders_cnt = c.execute("SELECT COUNT(*) FROM orders WHERE user_id=?", (uid,)).fetchone()[0]
        reg_date = c.execute("SELECT created_at FROM users WHERE user_id=?", (uid,)).fetchone()[0][:10]
        text = f"Profile\nID: {uid}\nJoined: {reg_date}\nBalance: {balance}₽\nStars: {stars}\nPassports: {orders_cnt}"
        edit_with_logo(call.message.chat.id, call.message.message_id, text, reply_markup=main_menu(uid))

    elif data == "my_orders":
        orders = c.execute("SELECT text, pack_name, created_at FROM orders WHERE user_id=? ORDER BY created_at DESC", (uid,)).fetchall()
        if not orders:
            text = "No passports yet"
        else:
            text = "Your passports:\n\n"
            for order in orders[:5]:
                text += f"{order[0]} -> {order[1]}\n{order[2][:10]}\n\n"
            if len(orders) > 5:
                text += f"...and {len(orders)-5} more"
        edit_with_logo(call.message.chat.id, call.message.message_id, text, reply_markup=main_menu(uid))

    elif data == "balance":
        balance = get_balance(uid)
        stars = get_stars(uid)
        bot.answer_callback_query(call.id, f"Balance: {balance}₽ | Stars: {stars}", show_alert=True)

    elif data == "topup":
        text = "Top up\n\n1⭐ = 1₽\n\nPackages:\n100⭐ = 100₽\n500⭐ = 450₽\n1000⭐ = 800₽\n\nContact @Wourld_Softs"
        edit_with_logo(call.message.chat.id, call.message.message_id, text, reply_markup=main_menu(uid))

def process_promo(message):
    uid = message.from_user.id
    code = message.text.strip().upper()
    amount, msg = use_promo_code(code, uid)
    if amount:
        send_with_logo(uid, f"Promo code activated! +{amount}₽", reply_markup=main_menu(uid))
    else:
        send_with_logo(uid, msg, reply_markup=main_menu(uid))

def get_text(message):
    uid = message.from_user.id
    text = message.text.strip()
    if not text or len(text) > 15:
        send_with_logo(uid, "Text must be 1-15 characters", reply_markup=main_menu(uid))
        return
    send_with_logo(uid, "Enter pack name (latin, numbers, _):\nExample: my_passport", reply_markup=back_button())
    bot.register_next_step_handler(message, get_pack_name, text)

def get_pack_name(message, text):
    uid = message.from_user.id
    pack_name = message.text.strip().lower()
    if not re.match(r'^[a-z0-9_]+$', pack_name):
        send_with_logo(uid, "Pack name: latin letters, numbers, _ only", reply_markup=main_menu(uid))
        return

    if get_balance(uid) < 50:
        send_with_logo(uid, "Need 50₽", reply_markup=main_menu(uid))
        return

    unique_id = str(uuid.uuid4())[:8]
    out_file = f"passport_{uid}_{unique_id}.gif"
    success = generate_animated_gif(text, out_file)

    if not success:
        send_with_logo(uid, "Creation failed. Try again.", reply_markup=main_menu(uid))
        return

    update_balance(uid, -50)
    save_order(uid, text, pack_name)
    pack_link = f"https://t.me/addemoji/{pack_name}"

    with open(out_file, 'rb') as anim:
        bot.send_document(
            uid,
            anim,
            caption=f"Passport created!\n\nText: {text}\nPack: {pack_name}\nSpent: 50₽\n\nAdd to Telegram:\n{pack_link}",
            reply_markup=main_menu(uid)
        )
    os.remove(out_file)

@bot.message_handler(commands=['admin'])
def admin(message):
    if message.from_user.id != ADMIN_ID:
        return
    total_users = c.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    total_balance = c.execute("SELECT SUM(balance) FROM users").fetchone()[0] or 0
    total_stars = c.execute("SELECT SUM(stars) FROM users").fetchone()[0] or 0
    total_orders = c.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    promo_count = c.execute("SELECT COUNT(*) FROM promo_codes").fetchone()[0]
    text = (
        f"Admin Panel\n\n"
        f"Users: {total_users}\n"
        f"Balance: {total_balance}₽\n"
        f"Stars: {total_stars}\n"
        f"Orders: {total_orders}\n"
        f"Promo codes: {promo_count}\n\n"
        f"Commands:\n"
        f"/addstars <user_id> <stars>\n"
        f"/addbalance <user_id> <amount>\n"
        f"/createpromo <amount> <max_uses>\n"
        f"/listpromo"
    )
    bot.send_message(ADMIN_ID, text)

@bot.message_handler(commands=['addstars'])
def add_stars_cmd(message):
    if message.from_user.id != ADMIN_ID:
        return
    try:
        uid = int(message.text.split()[1])
        stars = int(message.text.split()[2])
        add_stars(uid, stars)
        bot.reply_to(message, f"Added {stars}⭐ to user {uid}")
    except:
        bot.reply_to(message, "Usage: /addstars <user_id> <stars>")

@bot.message_handler(commands=['addbalance'])
def add_balance_cmd(message):
    if message.from_user.id != ADMIN_ID:
        return
    try:
        uid = int(message.text.split()[1])
        amount = int(message.text.split()[2])
        update_balance(uid, amount)
        bot.reply_to(message, f"Added {amount}₽ to user {uid}")
    except:
        bot.reply_to(message, "Usage: /addbalance <user_id> <amount>")

@bot.message_handler(commands=['createpromo'])
def create_promo_cmd(message):
    if message.from_user.id != ADMIN_ID:
        return
    try:
        parts = message.text.split()
        amount = int(parts[1])
        max_uses = int(parts[2]) if len(parts) > 2 else 1
        code = create_promo_code(amount, max_uses, ADMIN_ID)
        bot.reply_to(message, f"Promo code: {code}\nAmount: {amount}₽\nMax uses: {max_uses}")
    except:
        bot.reply_to(message, "Usage: /createpromo <amount> <max_uses>")

@bot.message_handler(commands=['listpromo'])
def list_promo_cmd(message):
    if message.from_user.id != ADMIN_ID:
        return
    codes = c.execute("SELECT code, amount, max_uses, used_count FROM promo_codes ORDER BY created_at DESC").fetchall()
    if not codes:
        bot.reply_to(message, "No promo codes")
        return
    text = "Promo Codes:\n\n"
    for code, amount, max_uses, used_count in codes:
        remaining = max_uses - used_count
        status = f"{remaining}/{max_uses} left" if remaining > 0 else "Expired"
        text += f"{code} — {amount}₽ — {status}\n"
    bot.send_message(ADMIN_ID, text)

print("Bot started")
bot.infinity_polling()