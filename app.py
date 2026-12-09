# -*- coding: utf-8 -*-
"""Roulette bot — V324 (Added: Same Color 2x & Same Size 2x, Plus Favorite Column)."""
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
BOT_VERSION = "V324"
TOKEN = os.getenv("BOT_TOKEN", "").strip()
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "").strip()
DB_FILE = os.getenv("DATABASE_PATH", "roulette.sqlite3")
PORT = int(os.getenv("PORT", "5000"))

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

def get_column_example(c: int) -> str:
    if c == 1: return "1, 4, 7"
    if c == 2: return "2, 5, 8"
    if c == 3: return "3, 6, 9"
    return ""

def get_column_name(c: int) -> str:
    if c == 1: return "الأول"
    if c == 2: return "الثاني"
    if c == 3: return "الثالث"
    return ""

def is_high(n: int) -> bool:
    return 19 <= n <= 36

def is_low(n: int) -> bool:
    return 1 <= n <= 18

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

# ============ CORE LOGIC ============
def analyze_favorite_column(history: list[int]) -> str:
    """الرقم يحب عموداً معيناً (مرتين فقط في آخر 150 لفة)."""
    recent = history[-150:] if len(history) >= 150 else history[:]
    last_num = history[-1]
    
    tracker = {i: {"col": None, "count": 0} for i in range(37)}
    
    for i in range(len(recent) - 1):
        num = recent[i]
        next_num = recent[i+1]
        if num == 0 or next_num == 0: continue
        col = get_column(next_num)
        if col == 0: continue
        
        state = tracker[num]
        if state["col"] == col:
            state["count"] += 1
        elif state["col"] is None:
            state["col"] = col
            state["count"] = 1
        else:
            state["col"] = col
            state["count"] = 1

    lines = ["🎯 <b>الأرقام التي تحب عموداً معيناً (مرتين فقط):</b>"]
    has_data = False

    for num in sorted(tracker.keys()):
        state = tracker[num]
        if state["count"] == 2:
            has_data = True
            num_str = f"🟢 <b>{num}</b> (طاح الآن)" if num == last_num else f"<b>{num}</b>"
            col_name = get_column_name(state["col"])
            col_example = get_column_example(state["col"])
            lines.append(f"• الرقم {num_str}: يحب العمود {col_name} ({col_example}) - تكرر مرتين.")

    if not has_data:
        lines.append("❌ لا توجد أرقام تطابق الشروط حالياً.")
    return "\n".join(lines)

def analyze_same_color(history: list[int]) -> str:
    """الرقم يتبعه لونين متتاليين متشابهين (مرتين فقط في آخر 250 لفة)."""
    recent = history[-250:] if len(history) >= 250 else history[:]
    last_num = history[-1]
    
    tracker = {i: {"color": None, "count": 0} for i in range(37)}
    
    for i in range(len(recent) - 2):
        num = recent[i]
        next1 = recent[i+1]
        next2 = recent[i+2]
        
        if num == 0 or next1 == 0 or next2 == 0: continue
        
        c1 = get_color(next1)
        c2 = get_color(next2)
        
        if c1 == c2 and c1 != "ZERO":
            state = tracker[num]
            if state["color"] == c1:
                state["count"] += 1
            else:
                state["color"] = c1
                state["count"] = 1
        else:
            tracker[num]["color"] = None
            tracker[num]["count"] = 0

    lines = ["🎯 <b>الأرقام التي يتبعها لونين متشابهين (مرتين فقط):</b>"]
    has_data = False

    for num in sorted(tracker.keys()):
        state = tracker[num]
        if state["count"] == 2:
            has_data = True
            num_str = f"🟢 <b>{num}</b> (طاح الآن)" if num == last_num else f"<b>{num}</b>"
            color_ar = get_color_ar(state["color"])
            lines.append(f"• الرقم {num_str} ({get_color_ar(get_color(num))}): تكرر {color_ar} في مرتين.")

    if not has_data:
        lines.append("❌ لا توجد أرقام تطابق الشروط حالياً.")
    return "\n".join(lines)

def analyze_same_size(history: list[int]) -> str:
    """الرقم يتبعه حجمين متتاليين متشابهين (مرتين فقط في آخر 250 لفة)."""
    recent = history[-250:] if len(history) >= 250 else history[:]
    last_num = history[-1]
    
    tracker = {i: {"size": None, "count": 0} for i in range(37)}
    
    for i in range(len(recent) - 2):
        num = recent[i]
        next1 = recent[i+1]
        next2 = recent[i+2]
        
        if num == 0 or next1 == 0 or next2 == 0: continue
        
        if is_high(next1) and is_high(next2):
            size_type = "كبير"
        elif is_low(next1) and is_low(next2):
            size_type = "صغير"
        else:
            tracker[num]["size"] = None
            tracker[num]["count"] = 0
            continue
            
        state = tracker[num]
        if state["size"] == size_type:
            state["count"] += 1
        else:
            state["size"] = size_type
            state["count"] = 1

    lines = ["🎯 <b>الأرقام التي يتبعها حجمين متشابهين (مرتين فقط):</b>"]
    has_data = False

    for num in sorted(tracker.keys()):
        state = tracker[num]
        if state["count"] == 2:
            has_data = True
            num_str = f"🟢 <b>{num}</b> (طاح الآن)" if num == last_num else f"<b>{num}</b>"
            size_ar = "كبير 🔺" if state["size"] == "كبير" else "صغير 🔻"
            lines.append(f"• الرقم {num_str} ({get_color_ar(get_color(num))}): تكرر {size_ar} في مرتين.")

    if not has_data:
        lines.append("❌ لا توجد أرقام تطابق الشروط حالياً.")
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
        c.execute("DELETE FROM updates_seen WHERE ts < ?", (int(time.time()) - 7 * 86400,))

def get_user(chat_id: str) -> dict[str, Any]:
    with connect_db() as c:
        row = c.execute("SELECT * FROM users WHERE chat_id=?", (str(chat_id),)).fetchone()
        if row is None:
            c.execute("INSERT INTO users(chat_id) VALUES(?)", (str(chat_id),))
            c.commit()
            row = c.execute("SELECT * FROM users WHERE chat_id=?", (str(chat_id),)).fetchone()
        return dict(row)

def save_user(chat_id: str, **vals: Any) -> None:
    allowed = {"history"}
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
        c.execute("INSERT INTO users(chat_id) VALUES(?) ON CONFLICT(chat_id) DO UPDATE SET history='[]'", (str(chat_id),))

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
        f"• يرسل 3 تقارير: (العمود المفضل، لونين متشابهين، حجمين متشابهين).\n"
        f"• يعرض الأرقام التي تكررت مرتين فقط.\n\n"
        f"<b>الاستخدام:</b>\n"
        f"1) أرسل السجل كاملاً (10 أرقام أو أكثر)\n"
        f"2) بعدها كل لفة كرقم واحد\n\n"
        f"/start /status /help"
    )

def handle_new_history(chat_id: str, numbers: list[int]) -> None:
    save_user(chat_id, history=numbers)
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

    history.append(number)
    save_user(chat_id, history=history)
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

    # 1. العمود المفضل
    send(chat_id, header + analyze_favorite_column(history))

    # 2. لونين متشابهين
    send(chat_id, analyze_same_color(history))

    # 3. حجمين متشابهين
    send(chat_id, analyze_same_size(history))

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
