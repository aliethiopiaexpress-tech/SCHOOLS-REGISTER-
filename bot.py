import csv
import io
import logging
import os
import re
import sqlite3
from datetime import datetime

from telegram import KeyboardButton, ReplyKeyboardMarkup, ReplyKeyboardRemove, Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(message)s", level=logging.INFO
)
log = logging.getLogger("school-bot")

TOKEN = os.environ["9191454164:AAF5FImCuvuSJ4HkXGarSQkX4t3McmCXJ-8"]
DB_PATH = os.environ.get("DB_PATH", "school.db")
SCHOOL_NAME = os.environ.get("ማህቶት አካዳሚ", "የእኛ ትምህርት ቤት")
ADMINS = {
    int(x) for x in os.environ.get("8744337344", "").split(",") if x.strip().isdigit()
}

GRADES = ["KG", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12"]

NAME, AGE, GRADE, PARENT, PHONE, CONFIRM = range(6)


# ---------- Database ----------
def db():
    return sqlite3.connect(DB_PATH)


def init_db():
    with db() as con:
        con.execute(
            """CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                telegram_id INTEGER,
                full_name TEXT NOT NULL,
                age INTEGER NOT NULL,
                grade TEXT NOT NULL,
                parent_name TEXT NOT NULL,
                phone TEXT NOT NULL,
                created_at TEXT NOT NULL
            )"""
        )


def save_student(tg_id, d):
    with db() as con:
        cur = con.execute(
            """INSERT INTO students
               (telegram_id, full_name, age, grade, parent_name, phone, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                tg_id,
                d["name"],
                d["age"],
                d["grade"],
                d["parent"],
                d["phone"],
                datetime.now().strftime("%Y-%m-%d %H:%M"),
            ),
        )
        return cur.lastrowid


def is_admin(user_id: int) -> bool:
    return user_id in ADMINS


# ---------- Registration flow ----------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        f"👋 እንኳን ወደ {ማህቶት አካዳሚ} የምዝገባ ቦት በደህና መጡ!\n\n"
        "ለመመዝገብ /register ይላኩ።\n"
        "በማንኛውም ጊዜ ለማቋረጥ /cancel ይላኩ።"
    )


async def register(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text(
        "📝 የተማሪውን ሙሉ ስም ያስገቡ (ስም፣ የአባት ስም፣ የአያት ስም)፦",
        reply_markup=ReplyKeyboardRemove(),
    )
    return NAME


async def get_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    name = update.message.text.strip()
    if len(name.split()) < 2 or len(name) > 80:
        await update.message.reply_text("⚠️ እባክዎ ቢያንስ ሁለት ስም ያስገቡ።")
        return NAME
    context.user_data["name"] = name
    await update.message.reply_text("🎂 የተማሪው እድሜ ስንት ነው? (ቁጥር ብቻ)")
    return AGE


async def get_age(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()
    if not text.isdigit() or not (3 <= int(text) <= 30):
        await update.message.reply_text("⚠️ ትክክለኛ እድሜ ያስገቡ (ከ 3 እስከ 30)።")
        return AGE
    context.user_data["age"] = int(text)
    rows = [GRADES[i : i + 4] for i in range(0, len(GRADES), 4)]
    await update.message.reply_text(
        "🏫 የሚመዘገብበትን ክፍል (Grade) ይምረጡ፦",
        reply_markup=ReplyKeyboardMarkup(
            rows, one_time_keyboard=True, resize_keyboard=True
        ),
    )
    return GRADE


async def get_grade(update: Update, context: ContextTypes.DEFAULT_TYPE):
    grade = update.message.text.strip()
    if grade not in GRADES:
        await update.message.reply_text("⚠️ እባክዎ ከቁልፎቹ ውስጥ አንዱን ይምረጡ።")
        return GRADE
    context.user_data["grade"] = grade
    await update.message.reply_text(
        "👨‍👩‍👦 የወላጅ/አሳዳጊ ሙሉ ስም ያስገቡ፦", reply_markup=ReplyKeyboardRemove()
    )
    return PARENT


async def get_parent(update: Update, context: ContextTypes.DEFAULT_TYPE):
    parent = update.message.text.strip()
    if len(parent) < 3 or len(parent) > 80:
        await update.message.reply_text("⚠️ ትክክለኛ ስም ያስገቡ።")
        return PARENT
    context.user_data["parent"] = parent
    kb = ReplyKeyboardMarkup(
        [[KeyboardButton("📱 ስልኬን አጋራ", request_contact=True)]],
        one_time_keyboard=True,
        resize_keyboard=True,
    )
    await update.message.reply_text(
        "📞 የወላጅ ስልክ ቁጥር ያስገቡ (ለምሳሌ 0911223344) ወይም ከታች ያለውን ቁልፍ ይጫኑ፦",
        reply_markup=kb,
    )
    return PHONE


async def get_phone(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message.contact:
        phone = update.message.contact.phone_number
    else:
        phone = update.message.text.strip().replace(" ", "")
    if not re.fullmatch(r"\+?\d{9,15}", phone):
        await update.message.reply_text("⚠️ ትክክለኛ ስልክ ቁጥር ያስገቡ።")
        return PHONE
    context.user_data["phone"] = phone
    d = context.user_data
    await update.message.reply_text(
        "🔎 መረጃዎን ያረጋግጡ፦\n\n"
        f"👤 ተማሪ: {d['name']}\n"
        f"🎂 እድሜ: {d['age']}\n"
        f"🏫 ክፍል: {d['grade']}\n"
        f"👨‍👩‍👦 ወላጅ: {d['parent']}\n"
        f"📞 ስልክ: {d['phone']}\n\n"
        "ትክክል ነው?",
        reply_markup=ReplyKeyboardMarkup(
            [["✅ አረጋግጥ", "❌ ሰርዝ"]], one_time_keyboard=True, resize_keyboard=True
        ),
    )
    return CONFIRM


async def confirm(update: Update, context: ContextTypes.DEFAULT_TYPE):
    answer = update.message.text.strip()
    if answer.startswith("✅"):
        sid = save_student(update.effective_user.id, context.user_data)
        await update.message.reply_text(
            f"🎉 ምዝገባው ተሳክቷል!\nየምዝገባ ቁጥር: #{sid}\n\nእናመሰግናለን።",
            reply_markup=ReplyKeyboardRemove(),
        )
        for admin in ADMINS:
            try:
                d = context.user_data
                await context.bot.send_message(
                    admin,
                    f"🆕 አዲስ ምዝገባ #{sid}\n{d['name']} | ክፍል {d['grade']} | {d['phone']}",
                )
            except Exception:
                log.warning("Admin notify failed: %s", admin)
        context.user_data.clear()
        return ConversationHandler.END
    if answer.startswith("❌"):
        return await cancel(update, context)
    await update.message.reply_text("እባክዎ ከቁልፎቹ አንዱን ይምረጡ።")
    return CONFIRM


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text(
        "🚫 ምዝገባው ተሰርዟል። እንደገና ለመጀመር /register ይላኩ።",
        reply_markup=ReplyKeyboardRemove(),
    )
    return ConversationHandler.END


# ---------- Admin commands ----------
async def myid(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(f"የእርስዎ Telegram ID: {update.effective_user.id}")


async def count(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return await update.message.reply_text("⛔ ፈቃድ የለዎትም።")
    with db() as con:
        total = con.execute("SELECT COUNT(*) FROM students").fetchone()[0]
        rows = con.execute(
            "SELECT grade, COUNT(*) FROM students GROUP BY grade"
        ).fetchall()
    lines = "\n".join(f"ክፍል {g}: {n}" for g, n in rows) or "-"
    await update.message.reply_text(f"📊 ጠቅላላ ተመዝጋቢ: {total}\n\n{lines}")


async def list_students(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return await update.message.reply_text("⛔ ፈቃድ የለዎትም።")
    with db() as con:
        rows = con.execute(
            "SELECT id, full_name, grade, phone FROM students ORDER BY id DESC LIMIT 20"
        ).fetchall()
    if not rows:
        return await update.message.reply_text("ምንም ምዝገባ የለም።")
    text = "\n".join(f"#{i} | {n} | ክፍል {g} | {p}" for i, n, g, p in rows)
    await update.message.reply_text("📋 የመጨረሻዎቹ 20 ምዝገባዎች:\n\n" + text)


async def export_csv(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return await update.message.reply_text("⛔ ፈቃድ የለዎትም።")
    with db() as con:
        rows = con.execute(
            "SELECT id, full_name, age, grade, parent_name, phone, created_at "
            "FROM students ORDER BY id"
        ).fetchall()
    text = io.StringIO()
    writer = csv.writer(text)
    writer.writerow(["ID", "Name", "Age", "Grade", "Parent", "Phone", "Date"])
    writer.writerows(rows)
    data = io.BytesIO(text.getvalue().encode("utf-8-sig"))
    await update.message.reply_document(document=data, filename="students.csv")


def main():
    init_db()
    app = Application.builder().token(TOKEN).build()

    conv = ConversationHandler(
        entry_points=[CommandHandler("register", register)],
        states={
            NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_name)],
            AGE: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_age)],
            GRADE: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_grade)],
            PARENT: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_parent)],
            PHONE: [
                MessageHandler(
                    (filters.TEXT & ~filters.COMMAND) | filters.CONTACT, get_phone
                )
            ],
            CONFIRM: [MessageHandler(filters.TEXT & ~filters.COMMAND, confirm)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(conv)
    app.add_handler(CommandHandler("myid", myid))
    app.add_handler(CommandHandler("count", count))
    app.add_handler(CommandHandler("list", list_students))
    app.add_handler(CommandHandler("export", export_csv))

    log.info("ቦቱ ተነስቷል")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
