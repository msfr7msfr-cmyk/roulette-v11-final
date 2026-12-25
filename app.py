# -*- coding: utf-8 -*-
"""Roulette bot — V385 (250 Spins, A -> B same size + same color, A repeats twice + Green Alert)."""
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
from typing import Any

import requests
from flask import Flask, abort, request

BOT_VERSION = "V385"
TOKEN = os.getenv("BOT_TOKEN", "").strip()
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "").strip()
DB_FILE = os.getenv("DATABASE_PATH", "roulette.sqlite3")
PORT = int(os.getenv("PORT", "5000"))
WINDOW = 250
MENTION_USER = os.getenv("MENTION_USER", "").strip()

app = Flask(__name__)
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
log = logging.getLogger("roulette_bot")
HTTP = requests.Session()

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
def get_color_line(n: int) -> str:
    if n in RED_NUMBERS: return "🔴🔴🔴🔴🔴🔴🔴🔴"
    if n in BLACK_NUMBERS: return "⚫⚫⚫⚫⚫⚫⚫⚫"
    return "🟢🟢🟢🟢🟢🟢🟢🟢"
def get_dozen(n: int) -> int:
    if n == 0: return 0
    if 1 <= n <= 12: return 1
    if 13 <= n <= 24: return 2
    return 3
def get_dozen_name(d: int) -> str:
    if d == 1: return "الأولى"
    if d == 2: return "الثانية"
    if d == 3: return "الثالثة"
    return ""
def get_dozen_example(d: int) -> str:
    if d == 1: return "1-12"
    if d == 2: return "13-24"
    if d == 3: return "25-36"
    return ""
def get_size(n: int) -> str:
    if n == 0: return "zero"
    if 1 <= n <= 18: return "small"
    return "big"
def get_size_ar(s: str) -> str:
    if s == "small": return "صغير 1-18"
    if s == "big": return "كبير 19-36"
    return "صفر"
def format_number_with_line(n: int) -> str:
    return f"{get_color_ar(get_color(n))} <b>{n}</b>\n{get_color_line(n)}"

# ================= الفكرة الجديدة فقط =================
# A يطيح، وبعده مباشرة B
# B لازم نفس حجم A + نفس لون A
# ✅ 25 🔴 كبير -> 30 🔴 كبير
# ✅ 20 ⚫ كبير -> 22 ⚫ كبير
# ✅ 3 🔴 صغير -> 7 🔴 صغير
# ✅ 2 ⚫ صغير -> 10 ⚫ صغير
# ❌ 25 🔴 كبير -> 22 ⚫ كبير = اللون اختلف
# ❌ 3 🔴 صغير -> 20 ⚫ كبير = الحجم واللون اختلفوا
# ❌ 25 🔴 كبير -> 12 🔴 صغير = الحجم اختلف
# ونفس A لازم يتكرر مرتين بهالشكل عشان يعرضه
# مثال: 25 -> 30 كبير أحمر، وبعدين 25 -> 27 كبير أحمر = 25 تكرر مرتين
# مثال: 3 -> 7 صغير أحمر، وبعدين 3 -> 5 صغير أحمر = 3 تكرر مرتين
# الصفر 0 ما يدخل، لأنه لا كبير ولا صغير
def is_valid_follow(a: int, b: int) -> bool:
    if a == 0 or b == 0:
        return False
    # نفس الحجم: كبير -> كبير، أو صغير -> صغير
    if get_size(a) != get_size(b):
        return False
    # نفس اللون: أحمر -> أحمر، أو أسود -> أسود
    if get_color(a) != get_color(b):
        return False
    return True

def get_pattern(history: list[int]):
    # يرجع: {A: [(A, B1), (A, B2), ...]}
    recent = history[-WINDOW:] if len(history) >= WINDOW else history[:]
    by_a = {}
    for i in range(len(recent) - 1):
        a = recent[i]
        b = recent[i+1]
        if is_valid_follow(a, b):
            by_a.setdefault(a, []).append((a, b))
    # بس اللي تكرر مرتين أو أكثر
    out = {}
    for a, pairs in by_a.items():
        if len(pairs) >= 2:
            out[a] = pairs
    return out

def format_pattern(history: list[int]) -> str:
    pattern = get_pattern(history)
    lines = [
        f"🎯 <b>الفكرة الجديدة - رقم يرجع ومعاه نفس الحجم ونفس اللون:</b>",
        "القاعدة: A -> B مباشرة، B نفس حجم A ونفس لونه، و A يتكرر مرتين بهالشكل"
    ]
    if not pattern:
        lines.append("❌ فاضي - مافي رقم تكرر مرتين بهالشكل للحين")
    else:
        # نرتب من الأكثر تكراراً
        sorted_a = sorted(pattern.items(), key=lambda x: len(x[1]), reverse=True)
        for a, pairs in sorted_a:
            a_color = get_color(a)
            a_size = get_size(a)
            lines.append(f"{format_number_with_line(a)}\n• الرقم <b>{a}</b> ({get_color_ar(a_color)} + {get_size_ar(a_size)}) تكرر <b>{len(pairs)} مرات</b> ومعاه نفس الحجم ونفس اللون:")
            for _, b in pairs:
                lines.append(f"  👉 {a} -> {b} ({get_color_ar(get_color(b))} + {get_size_ar(get_size(b))})")
            lines.append(f"  ✅ العب على: {get_color_ar(a_color)} + {get_size_ar(a_size)} بعد {a}")
    return "\n".join(lines)

def analyze_all(history: list[int]) -> str:
    if not history:
        return "❌ لا توجد بيانات كافية."
    return format_pattern(history)

def parse_numbers(text: str) -> list[int]:
    normalized = "".join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in text).strip()
    normalized = re.sub(r"[xX\*🟢]", " ", normalized)
    tokens = [t for t in re.split(r"[\s,;،؛|]+", normalized) if t]
    nums: list[int] = []
    for token in tokens:
        if re.fullmatch(r"\d{1,2}", token):
            n = int(token)
            if not 0 <= n <= 36: raise ValueError(f"الرقم {n} خارج النطاق (0-36)")
            nums.append(n); continue
        if re.fullmatch(r"\d{3,}", token):
            i, chunk, ok = 0, [], True
            while i < len(token):
                two = token[i:i+2]
                if len(two) == 2 and int(two) <= 36:
                    chunk.append(int(two)); i += 2
                elif int(token[i]) <= 36:
                    chunk.append(int(token[i])); i += 1
                else: ok = False; break
            if ok and chunk: nums.extend(chunk); continue
        raise ValueError(f"خطأ في الرمز: {token}")
    return nums

def parse_green(text: str) -> list[int]:
    greens = []
    for m in re.finditer(r"(\d{1,2})\s*[xX\*🟢]", text):
        n = int(m.group(1))
        if 0 <= n <= 36: greens.append(n)
    for m in re.finditer(r"(\d{1,2})\s+\d+\s*[xX]", text):
        n = int(m.group(1))
        if 0 <= n <= 36 and n not in greens: greens.append(n)
    return greens

def connect_db() -> sqlite3.Connection:
    c = sqlite3.connect(DB_FILE, timeout=20)
    c.row_factory = sqlite3.Row
    return c
def init_db() -> None:
    with connect_db() as c:
        c.execute("PRAGMA journal_mode=WAL;")
        c.executescript("CREATE TABLE IF NOT EXISTS users (chat_id TEXT PRIMARY KEY, history TEXT NOT NULL DEFAULT '[]'); CREATE TABLE IF NOT EXISTS updates_seen (update_id TEXT PRIMARY KEY, ts INTEGER NOT NULL);")
        try: c.execute("ALTER TABLE users ADD COLUMN loss_streak INTEGER NOT NULL DEFAULT 0")
        except Exception: pass
        try: c.execute("ALTER TABLE users ADD COLUMN pending_avoid TEXT NOT NULL DEFAULT '[]'")
        except Exception: pass
        c.execute("DELETE FROM updates_seen WHERE ts < ?", (int(time.time()) - 7 * 86400,))
def get_user(chat_id: str) -> dict[str, Any]:
    with connect_db() as c:
        row = c.execute("SELECT * FROM users WHERE chat_id=?", (str(chat_id),)).fetchone()
        if row is None:
            c.execute("INSERT INTO users(chat_id) VALUES(?)", (str(chat_id),)); c.commit()
            row = c.execute("SELECT * FROM users WHERE chat_id=?", (str(chat_id),)).fetchone()
        d = dict(row)
        if "loss_streak" not in d: d["loss_streak"] = 0
        if "pending_avoid" not in d: d["pending_avoid"] = "[]"
        return d
def save_user(chat_id: str, **vals: Any) -> None:
    allowed = {"history", "loss_streak", "pending_avoid"}; json_f = {"history", "pending_avoid"}
    fields, params = [], []
    for k, v in vals.items():
        if k not in allowed: continue
        if k in json_f: v = json.dumps(v, ensure_ascii=False)
        fields.append(f"{k}=?"); params.append(v)
    if not fields: return
    params.append(str(chat_id))
    with connect_db() as c: c.execute(f"UPDATE users SET {', '.join(fields)} WHERE chat_id=?", params)
def reset_user(chat_id: str) -> None:
    with connect_db() as c: c.execute("INSERT INTO users(chat_id) VALUES(?) ON CONFLICT(chat_id) DO UPDATE SET history='[]', loss_streak=0, pending_avoid='[]'", (str(chat_id),))
def claim_update(update_id: str) -> bool:
    with connect_db() as c:
        try: c.execute("INSERT INTO updates_seen(update_id, ts) VALUES(?, ?)", (str(update_id), int(time.time()))); return True
        except sqlite3.IntegrityError: return False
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
        if "parse" in err.lower() or "entities" in err.lower() or "tag" in err.lower():
            payload.pop("parse_mode", None); return HTTP.post(url, json=payload, timeout=15).ok
        return False
    except requests.RequestException: return False

def help_text() -> str:
    return (f"<b>بوت الروليت — {BOT_VERSION}</b>\n\n• الفكرة الجديدة فقط:\n  رقم A يطيح، وبعده مباشرة B\n  B نفس حجم A + نفس لونه\n  و A يتكرر مرتين بهالشكل\n  كبير -> كبير نفس اللون\n  صغير -> صغير نفس اللون\n  اللونين: أحمر 🔴 أو أسود ⚫\n  مثال: 25 🔴 كبير -> 30 🔴 كبير، وبعدين 25 -> 27 🔴 كبير\n  مثال: 3 🔴 صغير -> 7 🔴 صغير، وبعدين 3 -> 5 🔴 صغير\n\n<b>الألوان 🎨:</b>\n🔴 أحمر - ⚫ أسود - 🟢 صفر\n<b>الحجم 📏:</b>\nصغير 1-18 - كبير 19-36\n\n<b>العلامة الخضرا 🟢:</b>\nاذا طلعت علامة خضرا، ارسل الرقم مع x\nمثال: 28x\n\n<b>الاستخدام:</b>\n1) أرسل السجل كاملاً\n2) بعدها كل لفة كرقم واحد\n3) /status = القايمة الكاملة\n\n/start /status /help")

def send_green_alert(chat_id: str, green_num: int):
    mention = f"@{MENTION_USER} " if MENTION_USER else ""
    dz = get_dozen(green_num); dz_name = get_dozen_name(dz) if dz != 0 else "صفر"; dz_ex = get_dozen_example(dz) if dz != 0 else ""
    send(chat_id, f"🟢🟢🟢🟢🟢🟢🟢🟢\n<b>{mention}تنبيه علامة خضرا!</b>\n🟢🟢🟢🟢🟢🟢🟢🟢\n\n{format_number_with_line(green_num)}\n\n📍 <b>الرقم:</b> {green_num} عليه علامة خضرا 100x\n📦 <b>دزينته:</b> الدزينة {dz_name} ({dz_ex})\n\n👉 <b>انتبه! العلامة الخضرا طاحت على {green_num}</b>\n{mention}")

def handle_new_history(chat_id: str, numbers: list[int]) -> None:
    save_user(chat_id, history=numbers, loss_streak=0, pending_avoid=[])
    send_reports(chat_id, numbers, is_new=True)

def handle_spin(chat_id: str, update_id: str, number: int, is_green: bool = False) -> None:
    if not claim_update(update_id):
        send(chat_id, f"⚠️ {BOT_VERSION}: هذه الدورة سُجّلت مسبقاً."); return
    user = get_user(chat_id)
    history = json.loads(user["history"])
    if len(history) < 10:
        send(chat_id, f"⚠️ {BOT_VERSION}: أرسل السجل أولاً."); return
    if is_green: send_green_alert(chat_id, number)
    # ===== هل آخر رقمين صاروا A -> B صحيح؟ وهل A تكرر مرتين؟ =====
    prev_num = history[-1] if history else None
    history.append(number)
    save_user(chat_id, history=history, loss_streak=0, pending_avoid=[])
    alert = ""
    if prev_num is not None and is_valid_follow(prev_num, number):
        pattern = get_pattern(history)
        if prev_num in pattern:
            pairs = pattern[prev_num]
            cnt = len(pairs)
            a_color = get_color(prev_num)
            a_size = get_size(prev_num)
            pairs_txt = ", ".join([f"{a} -> {b}" for a, b in pairs])
            alert = f"\n\n🎯 <b>تنبيه! الفكرة كملت!</b>\n{format_number_with_line(prev_num)} ➡️ {format_number_with_line(number)}\n• الرقم <b>{prev_num}</b> ({get_color_ar(a_color)} + {get_size_ar(a_size)}) تكرر <b>{cnt} مرات</b> ومعاه نفس الحجم ونفس اللون:\n• {pairs_txt}\n👉 العب على: {get_color_ar(a_color)} + {get_size_ar(a_size)} بعد {prev_num}"
    msg = f"{format_number_with_line(number)}\n✅ تم تسجيل {number}\n📚 المجموع: {len(history)}"
    msg += alert
    send(chat_id, msg)

def send_reports(chat_id: str, history: list[int], is_new: bool, last_num: int = None):
    if is_new:
        first_num = history[0] if history else "-"; last_num_v = history[-1] if history else "-"
        send(chat_id, f"<b>{BOT_VERSION} — تم التفعيل</b>\n📚 إجمالي الأرقام المسجلة: {len(history)} لفة.\n🔢 أول رقم (الأقدم): <b>{first_num}</b>\n🔢 آخر رقم (الأجدد): <b>{last_num_v}</b>\n\n✅ تأكد: أول رقم لازم يكون الأقدم، وآخر رقم هو آخر لفة طاحت.\n\n" + analyze_all(history)); return
    send(chat_id, analyze_all(history))

def handle_status(chat_id: str, user: dict[str, Any], history: list[int]) -> None:
    if len(history) < 10:
        send(chat_id, f"{BOT_VERSION}: أرسل السجل أولاً."); return
    send_reports(chat_id, history, is_new=False, last_num=history[-1])

def process(message: dict[str, Any], update_id: str) -> None:
    chat = message.get("chat")
    if not isinstance(chat, dict) or "id" not in chat: return
    chat_id = str(chat["id"]); text = (message.get("text") or "").strip()
    if not text: return
    if text in ("/start", "/help"):
        if text == "/start": reset_user(chat_id)
        send(chat_id, help_text()); return
    user = get_user(chat_id); history = json.loads(user["history"])
    if text == "/status": handle_status(chat_id, user, history); return
    greens = parse_green(text)
    try: numbers = parse_numbers(text)
    except ValueError as e: send(chat_id, f"⚠️ {BOT_VERSION}: {html.escape(str(e))}"); return
    if not numbers: return
    if len(numbers) >= 10: handle_new_history(chat_id, numbers); return
    if len(numbers) == 1:
        if len(history) < 10:
            send(chat_id, f"{BOT_VERSION}: أرسل السجل أولاً (10 أرقام أو أكثر)."); return
        is_green = len(greens) > 0 and greens[0] == numbers[0]
        handle_spin(chat_id, update_id, numbers[0], is_green=is_green); return
    send(chat_id, f"{BOT_VERSION}: أرسل رقماً واحداً، أو سجلاً كاملاً للبدء.")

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
