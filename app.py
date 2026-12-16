# -*- coding: utf-8 -*-
"""Roulette bot — V364 (150 Spins + Red/Blue Lines)."""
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
BOT_VERSION = "V364"
TOKEN = os.getenv("BOT_TOKEN", "").strip()
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "").strip()
DB_FILE = os.getenv("DATABASE_PATH", "roulette.sqlite3")
PORT = int(os.getenv("PORT", "5000"))
WINDOW = 150  # غيرناه من 200 لـ 150
MIN_TOTAL = 3
AVOID_COUNT = 0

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
    if c == "BLACK": return "🔵 أزرق"
    return "🟢 صفر"

def get_color_line(n: int) -> str:
    # خط أحمر للأحمر، خط أزرق للأسود، خط أخضر للصفر
    if n in RED_NUMBERS: return "🔴🔴🔴🔴🔴🔴🔴🔴"
    if n in BLACK_NUMBERS: return "🔵🔵🔵🔵🔵🔵🔵🔵"
    return "🟢🟢🟢🟢🟢🟢🟢🟢"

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

def get_other_columns(avoid_cols: list[int]) -> list[int]:
    return [c for c in [1, 2, 3] if c not in avoid_cols]

def format_number_with_line(n: int) -> str:
    # ترتيب الرقم مع لونه وخطه
    return f"{get_color_ar(get_color(n))} <b>{n}</b>\n{get_color_line(n)}"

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

def get_avoiders(history: list[int]):
    recent = history[-WINDOW:] if len(history) >= WINDOW else history[:]
    col_counter = Counter()
    for num in recent:
        if num == 0: continue
        col_counter[get_column(num)] += 1
    dist = {}
    total = Counter()
    for i in range(len(recent) - 1):
        num, next_num = recent[i], recent[i+1]
        if num == 0 or next_num == 0: continue
        total[num] += 1
        if num not in dist:
            dist[num] = {1: 0, 2: 0, 3: 0}
        dist[num][get_column(next_num)] += 1
    avoiders = []
    avoiders_map = {}
    for num, d in dist.items():
        tot = total[num]
        if tot < MIN_TOTAL: continue
        avoids = [c for c in [1, 2, 3] if d[c] == AVOID_COUNT]
        if avoids:
            for av in avoids:
                avoiders.append((num, av, tot, dict(d)))
            avoiders_map[num] = avoids
    avoiders.sort(key=lambda x: x[2], reverse=True)
    return avoiders, avoiders_map, col_counter, recent

def analyze_avoiders(history: list[int]) -> str:
    avoiders, _, col_counter, recent = get_avoiders(history)
    if not col_counter:
        return "❌ لا توجد بيانات كافية."
    lines = [
        f"📊 <b>توزيع الأعمدة (آخر {WINDOW} لفة):</b> الأول {col_counter.get(1,0)} - الثاني {col_counter.get(2,0)} - الثالث {col_counter.get(3,0)}",
        "",
        f"🚫 <b>أرقام لا تذهب لعمود معين (0 بالضبط، 3+ مرات):</b>"
    ]
    if not avoiders:
        lines.append("❌ لا توجد أرقام تتجنب عموداً حالياً.")
    else:
        for num, av, tot, d in avoiders:
            others = get_other_columns([av])
            others_txt = " + ".join([f"{get_column_name(c)} ({get_column_example(c)})" for c in others])
            # ترتيب + خط ملون حسب لون الرقم
            lines.append(f"{format_number_with_line(num)}\n• ما راح للعمود {get_column_name(av)} أبداً - <b>0 من {tot}</b> - راح: الأول {d[1]} - الثاني {d[2]} - الثالث {d[3]}\n• العب على: {others_txt}\n")
    # آخر 10 أرقام مرتبة مع خطوط ملونة
    last10 = recent[-10:] if recent else []
    if last10:
        lines.append("📋 <b>آخر 10 أرقام مرتبة:</b>")
        for n in reversed(last10):
            lines.append(f"{get_color_ar(get_color(n))} <b>{n}</b> - عمود {get_column_name(get_column(n)) if n != 0 else 'صفر'}\n{get_color_line(n)}")
    return "\n".join(lines)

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
        try: c.execute("ALTER TABLE users ADD COLUMN loss_streak INTEGER NOT NULL DEFAULT 0")
        except Exception: pass
        try: c.execute("ALTER TABLE users ADD COLUMN pending_avoid TEXT NOT NULL DEFAULT '[]'")
        except Exception: pass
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
        if "pending_avoid" not in d: d["pending_avoid"] = "[]"
        return d

def save_user(chat_id: str, **vals: Any) -> None:
    allowed = {"history", "loss_streak", "pending_avoid"}
    json_f = {"history", "pending_avoid"}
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
        c.execute("INSERT INTO users(chat_id) VALUES(?) ON CONFLICT(chat_id) DO UPDATE SET history='[]', loss_streak=0, pending_avoid='[]'", (str(chat_id),))

def claim_update(update_id: str) -> bool:
    with connect_db() as c:
        try:
            c.execute("INSERT INTO updates_seen(update_id, ts) VALUES(?, ?)", (str(update_id), int(time.time())))
            return True
        except sqlite3.IntegrityError:
            return False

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
            payload.pop("parse_mode", None)
            return HTTP.post(url, json=payload, timeout=15).ok
        return False
    except requests.RequestException:
        return False

def help_text() -> str:
    return (
        f"<b>بوت الروليت — {BOT_VERSION}</b>\n\n"
        f"• يحسب لكل رقم العمود اللي ما راح له أبداً (0 بالضبط) في آخر 150 لفة.\n"
        f"• الشرط: الرقم طاح 3+ مرات، و 0 لعمود معين.\n"
        f"• اذا طاح الرقم، لا تلعب على عموده الصفر، العب على العمودين الثانيين.\n\n"
        f"<b>الاستخدام:</b>\n"
        f"1) أرسل السجل كاملاً (10 أرقام أو أكثر)\n"
        f"2) بعدها كل لفة كرقم واحد\n\n"
        f"/start /status /help"
    )

def handle_new_history(chat_id: str, numbers: list[int]) -> None:
    save_user(chat_id, history=numbers, loss_streak=0, pending_avoid=[])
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
    try:
        pending_avoid = json.loads(user.get("pending_avoid") or "[]")
        if not isinstance(pending_avoid, list): pending_avoid = []
    except: pending_avoid = []
    msgs = []
    if pending_avoid:
        if number != 0 and get_column(number) not in pending_avoid:
            msgs.append(f"✅ <b>ربح!</b> طاح {number} مو على العمود المتجنب")
            loss_streak = 0
        else:
            loss_streak += 1
            av_txt = " + ".join([get_column_name(c) for c in pending_avoid])
            msgs.append(f"❌ <b>خسارة {loss_streak}</b> - طاح {number} على العمود المتجنب {av_txt} - انكسر الصفر!")
        pending_avoid = []
    history.append(number)
    save_user(chat_id, history=history, loss_streak=loss_streak, pending_avoid=pending_avoid)
    _, avoiders_map, _, _ = get_avoiders(history)
    if number in avoiders_map:
        avoids = avoiders_map[number]
        others = get_other_columns(avoids)
        av_txt = " + ".join([get_column_name(c) for c in avoids])
        others_txt = " + ".join([f"{get_column_name(c)} ({get_column_example(c)})" for c in others])
        msgs.append(f"{format_number_with_line(number)}\n🚫 <b>إشارة لا تذهب:</b> طاح {number} وهو ما راح للعمود {av_txt} أبداً - <b>0</b>\n⛔ <b>لا تلعب على:</b> {av_txt}\n✅ <b>العب على:</b> {others_txt}\n📉 سلسلة الخسارة الحالية: {loss_streak}")
        pending_avoid = avoids
        save_user(chat_id, loss_streak=loss_streak, pending_avoid=pending_avoid)
    if msgs:
        send(chat_id, "\n\n".join(msgs))
    send_reports(chat_id, history, is_new=False, last_num=number)

def send_reports(chat_id: str, history: list[int], is_new: bool, last_num: int = None):
    if is_new:
        first_num = history[0] if history else "-"
        last_num_v = history[-1] if history else "-"
        send(chat_id, f"<b>{BOT_VERSION} — تم التفعيل</b>\n📚 إجمالي الأرقام المسجلة: {len(history)} لفة.\n🔢 أول رقم (الأقدم): <b>{first_num}</b>\n🔢 آخر رقم (الأجدد): <b>{last_num_v}</b>\n\n✅ تأكد: أول رقم لازم يكون الأقدم، وآخر رقم هو آخر لفة طاحت.\n\n" + analyze_avoiders(history))
        return
    last_num_str = "لا يوجد"
    if last_num is not None:
        last_num_str = f"<b>{last_num}</b> ({get_color_ar(get_color(last_num))})"
    elif history:
        last_num_str = f"<b>{history[-1]}</b> ({get_color_ar(get_color(history[-1]))})"
    first_num_str = f"<b>{history[0]}</b>" if history else "-"
    header = (
        f"<b>{BOT_VERSION} — اللفة: {last_num}</b>\n"
        f"{format_number_with_line(last_num) if last_num is not None else ''}\n"
        f"📚 <b>إجمالي الأرقام المسجلة:</b> {len(history)} لفة\n"
        f"🔢 <b>أول رقم (الأقدم):</b> {first_num_str}\n"
        f"🎯 <b>آخر رقم:</b> {last_num_str}\n\n"
    )
    if last_num == 0:
        header += "🟢 <b>تنبيه:</b> الرقم صفر (0) طاح للتو!\n\n"
    send(chat_id, header + analyze_avoiders(history))

def handle_status(chat_id: str, user: dict[str, Any], history: list[int]) -> None:
    if len(history) < 10:
        send(chat_id, f"{BOT_VERSION}: أرسل السجل أولاً.")
        return
    send_reports(chat_id, history, is_new=False, last_num=history[-1])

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
