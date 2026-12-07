# -*- coding: utf-8 -*-
"""Roulette bot — V314 (Added Same-Color Pairs 3-5, Keep All Old Sections)."""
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
BOT_VERSION = "V314"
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

def get_column_name(c: int) -> str:
    if c == 1: return "الأول (1, 4, 7...)"
    if c == 2: return "الثاني (2, 5, 8...)"
    if c == 3: return "الثالث (3, 6, 9...)"
    return ""

def get_dozen(n: int) -> int:
    if 1 <= n <= 12: return 1
    if 13 <= n <= 24: return 2
    if 25 <= n <= 36: return 3
    return 0

def get_dozen_name(d: int) -> str:
    if d == 1: return "الأول (1-12)"
    if d == 2: return "الثاني (13-24)"
    if d == 3: return "الثالث (25-36)"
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
def get_strongest(history: list[int]) -> tuple[int, int, int, int]:
    recent_90 = history[-90:] if len(history) >= 90 else history[:]
    col_counter = Counter()
    doz_counter = Counter()

    for num in recent_90:
        if num == 0: continue
        c = get_column(num)
        d = get_dozen(num)
        if c > 0: col_counter[c] += 1
        if d > 0: doz_counter[d] += 1

    if not col_counter or not doz_counter:
        return 0, 0, 0, 0

    top_col, col_count = col_counter.most_common(1)[0]
    top_doz, doz_count = doz_counter.most_common(1)[0]
    return top_col, col_count, top_doz, doz_count

def analyze_strongest(history: list[int]) -> str:
    top_col, col_count, top_doz, doz_count = get_strongest(history)
    if top_col == 0 or top_doz == 0:
        return "❌ لا توجد بيانات كافية."

    col_absence = 0
    for n in reversed(history):
        if get_column(n) == top_col: break
        col_absence += 1
        
    doz_absence = 0
    for n in reversed(history):
        if get_dozen(n) == top_doz: break
        doz_absence += 1

    col_alert = " 🟢 العب 10" if col_absence >= 10 else ""
    doz_alert = " 🟢 العب 10" if doz_absence >= 10 else ""

    lines = ["🔥 <b>تحليل القوة (آخر 90 لفة):</b>"]
    lines.append(f"📊 <b>أقوى عمود:</b> {get_column_name(top_col)} (طاح {col_count} مرة){col_alert}")
    lines.append(f"📊 <b>أقوى مربع:</b> {get_dozen_name(top_doz)} (طاح {doz_count} مرة){doz_alert}")
    return "\n".join(lines)

def analyze_absence_alert(history: list[int]) -> str:
    top_col, _, top_doz, _ = get_strongest(history)
    if top_col == 0 or top_doz == 0:
        return ""

    streak = 0
    for n in reversed(history):
        if n == 0: continue
        if get_column(n) == top_col or get_dozen(n) == top_doz:
            break
        streak += 1

    if streak >= 10:
        return f"🟢 <b>تنبيه:</b> لم يذهب العمود أو المربع {streak} مرات!"
    else:
        return ""

def analyze_interrupted_streak(history: list[int], mode: str) -> str:
    recent = history[-250:] if len(history) >= 250 else history[:]
    last_num = history[-1]
    
    tracker = {i: {"streak": 0, "target": None} for i in range(37)}
    
    for i in range(len(recent) - 1):
        num = recent[i]
        next_num = recent[i+1]
        
        if num == 0 or next_num == 0: continue
        
        if mode == 'color':
            target_val = get_color(next_num)
        else:
            if is_high(next_num): target_val = "HIGH"
            elif is_low(next_num): target_val = "LOW"
            else: target_val = None
            
        if target_val is None: continue
        
        state = tracker[num]
        
        if state["target"] is None:
            state["target"] = target_val
            state["streak"] = 1
        else:
            if target_val == state["target"]:
                state["streak"] += 1
            else:
                state["streak"] = 0
                state["target"] = None

    title = "السلاسل المتقطعة (اللون)" if mode == 'color' else "السلاسل المتقطعة (كبير/صغير)"
    lines = [f"🎯 <b>{title} (4 إلى 8 مرات):</b>"]
    has_data = False

    for num in sorted(tracker.keys()):
        state = tracker[num]
        count = state["streak"]
        
        if 4 <= count <= 8:
            has_data = True
            if mode == 'color':
                target_ar = get_color_ar(state["target"])
            else:
                target_ar = "كبير 🔺" if state["target"] == "HIGH" else "صغير 🔻"
                
            num_str = f"🟢 <b>{num}</b> (طاح الآن)" if num == last_num else f"<b>{num}</b>"
            lines.append(f"• الرقم {num_str}: تبعه {target_ar} <b>{count}</b> مرات. <b>العب 30!</b>")

    if not has_data:
        lines.append("❌ لا توجد أرقام تطابق الشروط حالياً.")

    return "\n".join(lines)

def analyze_pairs_streak(history: list[int], mode: str) -> str:
    """
    يحلل اللفتين المتتاليتين من نفس النوع (حجم أو لون).
    يعرض الأرقام التي تكرر معها هذا السيناريو من 3 إلى 5 مرات.
    """
    recent = history[-250:] if len(history) >= 250 else history[:]
    last_num = history[-1]
    
    tracker = {i: {"count": 0, "type": None} for i in range(37)}
    
    for i in range(len(recent) - 2):
        num = recent[i]
        next1 = recent[i+1]
        next2 = recent[i+2]
        
        if num == 0 or next1 == 0 or next2 == 0: continue
        
        if mode == 'size':
            if is_high(next1) and is_high(next2):
                pair_type = "كبير"
            elif is_low(next1) and is_low(next2):
                pair_type = "صغير"
            else:
                tracker[num]["count"] = 0
                tracker[num]["type"] = None
                continue
        else:
            color1 = get_color(next1)
            color2 = get_color(next2)
            if color1 == color2 and color1 != "ZERO":
                pair_type = get_color_ar(color1)
            else:
                tracker[num]["count"] = 0
                tracker[num]["type"] = None
                continue
            
        state = tracker[num]
        if state["type"] == pair_type:
            state["count"] += 1
        else:
            state["type"] = pair_type
            state["count"] = 1

    title = "لفتين كبير/صغير" if mode == 'size' else "لفتين لون"
    lines = [f"🎯 <b>الأرقام التي يتبعها {title} (3 إلى 5 مرات):</b>"]
    has_data = False

    for num in sorted(tracker.keys()):
        state = tracker[num]
        if 3 <= state["count"] <= 5:
            has_data = True
            num_str = f"🟢 <b>{num}</b> (طاح الآن)" if num == last_num else f"<b>{num}</b>"
            lines.append(f"• الرقم {num_str} ({get_color_ar(get_color(num))}): تكرر <b>{state['type']}</b> في <b>{state['count']}</b> مرات.")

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
        f"• يرسل 6 تقارير: (القوة، التنبيه، اللون، الحجم، لفتين حجم، لفتين لون).\n"
        f"• يعرض لفتين الحجم واللون من 3 إلى 5 مرات.\n\n"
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
    last_num_str = "لا يوجد"
    if last_num is not None:
        last_num_str = f"<b>{last_num}</b> ({get_color_ar(get_color(last_num))})"
    elif history:
        last_num_str = f"<b>{history[-1]}</b> ({get_color_ar(get_color(history[-1]))})"
        
    header = (
        f"<b>{BOT_VERSION} — {'تم التفعيل' if is_new else f'اللفة: {last_num}'}</b>\n"
        f"📚 <b>إجمالي الأرقام المسجلة:</b> {len(history)} لفة\n"
        f"🎯 <b>آخر رقم:</b> {last_num_str}\n\n"
    )
    
    if last_num == 0: 
        header += "🟢 <b>تنبيه:</b> الرقم صفر (0) طاح للتو!\n\n"

    # 1. تقرير القوة
    send(chat_id, header + analyze_strongest(history))

    # 2. تقرير التنبيه
    alert_report = analyze_absence_alert(history)
    if alert_report:
        send(chat_id, alert_report)

    # 3. سلاسل اللون (الأرقام)
    send(chat_id, analyze_interrupted_streak(history, 'color'))

    # 4. سلاسل الحجم (الأرقام)
    send(chat_id, analyze_interrupted_streak(history, 'size'))

    # 5. لفتين كبير/صغير (الأرقام)
    send(chat_id, analyze_pairs_streak(history, 'size'))

    # 6. لفتين لون (الأرقام) - المربع الجديد
    send(chat_id, analyze_pairs_streak(history, 'color'))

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
