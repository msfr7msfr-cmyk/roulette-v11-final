# -*- coding: utf-8 -*-
"""Roulette bot — V359 (All Columns: 100 Spins + Most + 75%)."""
from __future__ import annotations

import hmac
import html
import json
import logging
import os
import re
import secrets
import sqlite3
import time
import unicodedata
from collections import Counter
from typing import Any

import requests
from flask import Flask, abort, request

# ============ CONFIG ============
BOT_VERSION = "V359"
TOKEN = os.getenv("BOT_TOKEN", "").strip()
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "").strip()
DB_FILE = os.getenv("DATABASE_PATH", "roulette.sqlite3")
PORT = int(os.getenv("PORT", "5000"))
WINDOW = 100
MIN_WINS = 2
MIN_RATE = 0.75

app = Flask(__name__)
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
log = logging.getLogger("roulette_bot")
HTTP = requests.Session()

# ============ WHEEL & CATEGORIES ============
WHEEL = list(range(37))
WHEEL_SIZE = 37
WHEEL_INDEX = {n: i for i, n in enumerate(WHEEL)}
RED_NUMBERS = {1, 3, 5, 7, 9, 12, 14, 16, 18, 19, 21, 23, 25, 27, 30, 32, 34, 36}
BLACK_NUMBERS = {2, 4, 6, 8, 10, 11, 13, 15, 17, 20, 22, 24, 26, 28, 29, 31, 33, 35}

def get_color(n: int):
    if n in RED_NUMBERS: return "RED"
    if n in BLACK_NUMBERS: return "BLACK"
    return "ZERO"

def get_color_ar(c: str) -> str:
    if c == "RED": return "🔴 أحمر"
    if c == "BLACK": return "⚫ أسود"
    return "🟢 صفر"

def get_column(n: int) -> int:
    if n == 0: return 0
    if n % 3 == 1: return 1
    if n % 3 == 2: return 2
    return 3

def get_column_name(c: int) -> str:
    if c == 1: return "الأول"
    if c == 2: return "الثاني"
    if c == 3: return "الثالث"
    return ""

def get_column_example(c: int) -> str:
    if c == 1: return "1, 4, 7"
    if c == 2: return "2, 5, 8"
    if c == 3: return "3, 6, 9"
    return ""

# ============ PARSING ============
def parse_numbers(text: str) -> list[int]:
    normalized = "".join(
        str(unicodedata.decimal(c)) if c.isdecimal() else c for c in text
    ).strip()
    tokens = [t for t in re.split(r"[\s,;،؛|]+", normalized) if t]
    nums: list[int] = []
    for token in tokens:
        if re.fullmatch(r"\d{1,2}", token):
            n = int(token)
            if not 0 <= n <= 36:
                raise ValueError(f"الرقم {n} خارج النطاق (0-36)")
            nums.append(n)
            continue
        if re.fullmatch(r"\d{3,}", token):
            i, chunk, ok = 0, [], True
            while i < len(token):
                two = token[i:i+2]
                if len(two) == 2 and int(two) <= 36:
                    chunk.append(int(two)); i += 2
                elif int(token[i]) <= 36:
                    chunk.append(int(token[i])); i += 1
                else:
                    ok = False; break
            if ok and chunk:
                nums.extend(chunk); continue
        raise ValueError(f"خطأ في الرمز: {token}")
    return nums

# ============ CORE LOGIC - ALL COLUMNS ============
# لكل رقم: نلاقي عموده المفضل (العمود اللي يروح له أكثر شي)
# شرط: راح له مرتين أو أكثر + نسبة 75% وفوق
def get_lovers(history: list[int]):
    recent = history[-WINDOW:] if len(history) >= WINDOW else history[:]
    col_counter = Counter()
    for num in recent:
        if num == 0: continue
        col_counter[get_column(num)] += 1

    # توزيع كل رقم على الأعمدة الثلاثة
    # dist[num][col] = كم مرة راح له
    dist = {}
    total = Counter()
    for i in range(len(recent) - 1):
        num, next_num = recent[i], recent[i+1]
        if num == 0 or next_num == 0: continue
        total[num] += 1
        if num not in dist:
            dist[num] = {1: 0, 2: 0, 3: 0}
        dist[num][get_column(next_num)] += 1

    lovers = []  # (num, best_col, wins, total, rate)
    lovers_map = {}  # num -> (best_col, wins, total, rate)
    for num, d in dist.items():
        tot = total[num]
        # العمود المفضل = الأكثر ذهاباً
        best_col = max(d, key=lambda k: d[k])
        wins = d[best_col]
        rate = wins / tot if tot else 0
        if wins >= MIN_WINS and rate >= MIN_RATE:
            lovers.append((num, best_col, wins, tot, rate))
            lovers_map[num] = (best_col, wins, tot, rate)

    # ترتيب: الأكثر ربحاً أولاً، بعدها الأعلى نسبة
    lovers.sort(key=lambda x: (x[2], x[4]), reverse=True)
    return lovers, lovers_map, col_counter, recent

def analyze_all_columns(history: list[int]) -> str:
    lovers, _, col_counter, recent = get_lovers(history)
    last_num = history[-1] if history else None
    if not col_counter:
        return "❌ لا توجد بيانات كافية."
    lines = [
        f"📊 <b>توزيع الأعمدة (آخر {WINDOW} لفة):</b> الأول {col_counter.get(1,0)} - الثاني {col_counter.get(2,0)} - الثالث {col_counter.get(3,0)}",
        "",
        f"🎯 <b>الأرقام الأكثر ذهاباً لعمودها المفضل (نسبة 75%+):</b>"
    ]
    if not lovers:
        lines.append("❌ لا توجد أرقام تطابق الشروط حالياً.")
    else:
        # نجمعهم حسب العمود
        for col in [1, 2, 3]:
            col_lovers = [x for x in lovers if x[1] == col]
            if col_lovers:
                lines.append(f"\n<b>— العمود {get_column_name(col)} ({get_column_example(col)}):</b>")
                for num, best_col, wins, tot, rate in col_lovers:
                    num_str = f"🟢 <b>{num}</b> (طاح الآن)" if num == last_num else f"<b>{num}</b>"
                    lines.append(f"• الرقم {num_str} ({get_color_ar(get_color(num))}): راح {wins} من {tot} ({int(rate*100)}%).")
    return "\n".join(lines)

# ============ DATABASE ============
def connect_db() -> sqlite3.Connection:
    c = sqlite3.connect(DB_FILE, timeout=20)
    c.row_factory = sqlite3.Row
    return c

def init_db() -> None:
    with connect_db() as c:
        c.execute("PRAGMA journal_mode=WAL;")
        c.executescript("""
            CREATE TABLE IF NOT EXISTS users (chat_id TEXT PRIMARY KEY, history TEXT NOT NULL DEFAULT '[]');
            CREATE TABLE IF NOT EXISTS updates_seen (update_id TEXT PRIMARY KEY, ts INTEGER NOT NULL);
        """)
        try:
            c.execute("ALTER TABLE users ADD COLUMN loss_streak INTEGER NOT NULL DEFAULT 0")
        except Exception:
            pass
        try:
            c.execute("ALTER TABLE users ADD COLUMN pending_col INTEGER NOT NULL DEFAULT 0")
        except Exception:
            pass
        c.execute("DELETE FROM updates_seen WHERE ts < ?", (int(time.time()) - 7 * 86400,))

def get_user(chat_id: str) -> dict[str, Any]:
    with connect_db() as c:
        row = c.execute("SELECT * FROM users WHERE chat_id=?", (str(chat_id),)).fetchone()
        if row is None:
            c.execute("INSERT INTO users(chat_id) VALUES(?)", (str(chat_id),))
            c.commit()
            row = c.execute("SELECT * FROM users WHERE chat_id=?", (str(chat_id),)).fetchone()
        d = dict(row)
        if "loss_streak" not in d: d["loss_streak"] = 0
        if "pending_col" not in d: d["pending_col"] = 0
        return d

def save_user(chat_id: str, **vals: Any) -> None:
    allowed = {"history", "loss_streak", "pending_col"}
    json_f = {"history"}
    fields, params = [], []
    for k, v in vals.items():
        if k not in allowed: continue
        if k in json_f: v = json.dumps(v, ensure_ascii=False)
        fields.append(f"{k}=?"); params.append(v)
    if not fields: return
    params.append(str(chat_id))
    with connect_db() as c:
        c.execute(f"UPDATE users SET {', '.join(fields)} WHERE chat_id=?", params)

def reset_user(chat_id: str) -> None:
    with connect_db() as c:
        c.execute("INSERT INTO users(chat_id) VALUES(?) ON CONFLICT(chat_id) DO UPDATE SET history='[]', loss_streak=0, pending_col=0", (str(chat_id),))

def claim_update(update_id: str) -> bool:
    with connect_db() as c:
        try:
            c.execute("INSERT INTO updates_seen(update_id, ts) VALUES(?, ?)", (str(update_id), int(time.time())))
            return True
        except sqlite3.IntegrityError:
            return False

# ============ TELEGRAM ============
def send(chat_id: str, text: str) -> bool:
    if not TOKEN: return False
    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    payload = {"chat_id": chat_id, "text": text, "disable_web_page_preview": True, "parse_mode": "HTML"}
    try:
        r = HTTP.post(url, json=payload, timeout=15)
        if r.ok: return True
        err = ""
        try: err = r.json().get("description", "")
        except: pass
        log.warning(f"send failed: status={r.status_code} desc={err}")
        if "parse" in err.lower() or "entities" in err.lower() or "tag" in err.lower():
            payload.pop("parse_mode", None)
            return HTTP.post(url, json=payload, timeout=15).ok
        return False
    except requests.RequestException:
        log.exception("send failed")
        return False

# ============ HANDLERS ============
def help_text() -> str:
    return (
        f"<b>بوت الروليت — {BOT_VERSION}</b>\n\n"
        f"• يحسب لكل رقم عموده المفضل في آخر 100 لفة.\n"
        f"• يعرض الأرقام الأكثر ذهاباً لعمودها (نسبة 75%+).\n"
        f"• ينبهك للثالثة بعد خسارتين.\n\n"
        f"<b>الاستخدام:</b>\n"
        f"1) أرسل السجل كاملاً (10 أرقام أو أكثر)\n"
        f"2) بعدها كل لفة كرقم واحد\n\n"
        f"/start /status /help"
    )

def handle_new_history(chat_id: str, numbers: list[int]) -> None:
    save_user(chat_id, history=numbers, loss_streak=0, pending_col=0)
    send_reports(chat_id, numbers, is_new=True)

def handle_spin(chat_id: str, update_id: str, number: int) -> None:
    if not claim_update(update_id):
        send(chat_id, f"⚠️ {BOT_VERSION}: هذه الدورة سُجّلت مسبقاً.")
        return
    user = get_user(chat_id)
    history = json.loads(user["history"])
    if len(history) < 10:
        send(chat_id, f"⚠️ {BOT_VERSION}: أرسل السجل أولاً.")
        return

    loss_streak = int(user.get("loss_streak") or 0)
    pending_col = int(user.get("pending_col") or 0)

    result_msg = ""
    if pending_col != 0:
        if number != 0 and get_column(number) == pending_col:
            result_msg = f"✅ <b>ربح!</b> طاح {number} على العمود {get_column_name(pending_col)}"
            loss_streak = 0
        else:
            loss_streak += 1
            result_msg = f"❌ <b>خسارة {loss_streak}</b> - طاح {number} مو على العمود"
        pending_col = 0

    history.append(number)
    save_user(chat_id, history=history, loss_streak=loss_streak, pending_col=pending_col)

    # نحسب العشاق بعد إضافة الرقم الجديد
    _, lovers_map, _, _ = get_lovers(history)

    if number in lovers_map:
        best_col, wins, tot, rate = lovers_map[number]
        if loss_streak >= 2:
            send(chat_id, f"🔥🔥 <b>الثالثة - العب الحين للربح</b>\n\n🎯 طاح {number} وهو من الأرقام الأكثر ذهاباً لعموده المفضل\n📉 خسرت مرتين قبلها\n💰 الحين حط على العمود {get_column_name(best_col)} ({get_column_example(best_col)}) - راح له {wins} من {tot} ({int(rate*100)}%)")
            pending_col = best_col
        else:
            send(chat_id, f"🎯 <b>إشارة:</b> طاح {number} وهو من الأرقام الأكثر ذهاباً لعموده المفضل\n💰 حط على العمود {get_column_name(best_col)} ({get_column_example(best_col)}) - راح له {wins} من {tot} ({int(rate*100)}%)\n📉 سلسلة الخسارة الحالية: {loss_streak}")
            pending_col = best_col
        save_user(chat_id, loss_streak=loss_streak, pending_col=pending_col)
    elif result_msg:
        send(chat_id, result_msg)

    send_reports(chat_id, history, is_new=False, last_num=number)

def send_reports(chat_id: str, history: list[int], is_new: bool, last_num: int = None):
    if is_new:
        send(chat_id, f"<b>{BOT_VERSION} — تم التفعيل</b>\n📚 إجمالي الأرقام المسجلة: {len(history)} لفة.")
        return

    last_num_str = "لا يوجد"
    if last_num is not None:
        last_num_str = f"<b>{last_num}</b> ({get_color_ar(get_color(last_num))})"
    elif history:
        last_num_str = f"<b>{history[-1]}</b> ({get_color_ar(get_color(history[-1]))})"

    header = (
        f"<b>{BOT_VERSION} — اللفة: {last_num}</b>\n"
        f"📚 <b>إجمالي الأرقام المسجلة:</b> {len(history)} لفة\n"
        f"🎯 <b>آخر رقم:</b> {last_num_str}\n\n"
    )

    if last_num == 0:
        header += "🟢 <b>تنبيه:</b> الرقم صفر (0) طاح للتو!\n\n"

    send(chat_id, header + analyze_all_columns(history))

def handle_status(chat_id: str, user: dict[str, Any], history: list[int]) -> None:
    if len(history) < 10:
        send(chat_id, f"{BOT_VERSION}: أرسل السجل أولاً.")
        return
    send_reports(chat_id, history, is_new=False, last_num=history[-1])

# ============ ROUTER ============
def process(message: dict[str, Any], update_id: str) -> None:
    chat = message.get("chat")
    if not isinstance(chat, dict) or "id" not in chat: return
    chat_id = str(chat["id"])
    text = (message.get("text") or "").strip()
    if not text: return

    if text in ("/start", "/help"):
        if text == "/start": reset_user(chat_id)
        send(chat_id, help_text()); return

    user = get_user(chat_id)
    history = json.loads(user["history"])

    if text == "/status": handle_status(chat_id, user, history); return

    try: numbers = parse_numbers(text)
    except ValueError as e: send(chat_id, f"⚠️ {BOT_VERSION}: {html.escape(str(e))}"); return

    if not numbers: return

    if len(numbers) >= 10: handle_new_history(chat_id, numbers); return

    if len(numbers) == 1:
        if len(history) < 10:
            send(chat_id, f"{BOT_VERSION}: أرسل السجل أولاً (10 أرقام أو أكثر).")
            return
        handle_spin(chat_id, update_id, numbers[0]); return

    send(chat_id, f"{BOT_VERSION}: أرسل رقماً واحداً، أو سجلاً كاملاً للبدء.")

# ============ WEBHOOK ============
@app.get("/")
def home() -> tuple[str, int]: return f"ok {BOT_VERSION}", 200

@app.post("/telegram-webhook")
def webhook() -> tuple[str, int]:
    if WEBHOOK_SECRET:
        token = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
        if not hmac.compare_digest(token, WEBHOOK_SECRET): abort(403)
    update = request.get_json(silent=True)
    if not isinstance(update, dict): return "ok", 200
    msg = update.get("message")
    if not isinstance(msg, dict): return "ok", 200
    uid = str(update.get("update_id") or secrets.token_hex(8))
    try: process(msg, uid)
    except Exception: log.exception("handler error")
    return "ok", 200

init_db()
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=PORT)
