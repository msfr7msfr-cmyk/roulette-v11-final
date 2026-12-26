# -*- coding: utf-8 -*-
"""Roulette bot — V400 (Each color alone + Dynamic)."""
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

BOT_VERSION = "V400"
TOKEN = os.getenv("BOT_TOKEN", "").strip()
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "").strip()
DB_FILE = os.getenv("DATABASE_PATH", "roulette.sqlite3")
PORT = int(os.getenv("PORT", "5000"))
MENTION_USER = os.getenv("MENTION_USER", "").strip()

app = Flask(__name__)
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
log = logging.getLogger("roulette_bot")
HTTP = requests.Session()

RED_NUMBERS = {1, 3, 5, 7, 9, 12, 14, 16, 18, 19, 21, 23, 25, 27, 30, 32, 34, 36}
BLACK_NUMBERS = {2, 4, 6, 8, 10, 11, 13, 15, 17, 20, 22, 24, 26, 28, 29, 31, 33, 35}
COL1 = [1, 4, 7, 10, 13, 16, 19, 22, 25, 28, 31, 34]
COL2 = [2, 5, 8, 11, 14, 17, 20, 23, 26, 29, 32, 35]
COL3 = [3, 6, 9, 12, 15, 18, 21, 24, 27, 30, 33, 36]
WINDOW = 100  # نحسب من آخر 100 لفة، عشان البوت ينتبه إذا تغير العمود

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
def get_column(n: int) -> int:
    if n == 0: return 0
    if n in COL1: return 1
    if n in COL2: return 2
    return 3
def format_number_with_line(n: int) -> str:
    return f"{get_color_ar(get_color(n))} <b>{n}</b>\n{get_color_line(n)}"

# ===== V400 - كل لون بروحه + ذكي =====
def get_dynamic(history: list[int]):
    recent = history[-WINDOW:] if len(history) > WINDOW else history
    freq = {}
    for n in recent: freq[n] = freq.get(n, 0) + 1

    # --- الأسود بروحه: يحب عمود شنو؟ ---
    black = [n for n in recent if n in BLACK_NUMBERS]
    b_cnt = {1: 0, 2: 0, 3: 0}
    for n in black: b_cnt[get_column(n)] += 1
    black_fav_col = max(b_cnt, key=lambda k: b_cnt[k])

    # --- الأحمر بروحه: يحب عمود شنو؟ ---
    red = [n for n in recent if n in RED_NUMBERS]
    r_cnt = {1: 0, 2: 0, 3: 0}
    for n in red: r_cnt[get_column(n)] += 1
    red_fav_col = max(r_cnt, key=lambda k: r_cnt[k])

    # --- الأرقام على نفس العمود اللي يحبه ---
    # أسود قوي = أقوى أرقام سوداء في عمود الأسود اللي يحبه فقط
    def col_numbers(col):
        if col == 1: return COL1
        if col == 2: return COL2
        return COL3
    black_candidates = [n for n in col_numbers(black_fav_col) if n in BLACK_NUMBERS]
    red_candidates = [n for n in col_numbers(red_fav_col) if n in RED_NUMBERS]
    # رتب من الأقوى للأضعف، حسب آخر 100 لفة
    black_strong = sorted(black_candidates, key=lambda x: (-freq.get(x, 0), x))
    red_strong = sorted(red_candidates, key=lambda x: (-freq.get(x, 0), x))
    # ناخذ 8 بس، عشان ما نلعب على الضعيف
    black_strong = black_strong[:8]
    red_strong = red_strong[:8]

    return {
        "recent": recent, "freq": freq,
        "black_fav_col": black_fav_col, "black_cnt": b_cnt,
        "red_fav_col": red_fav_col, "red_cnt": r_cnt,
        "black_strong": black_strong, "red_strong": red_strong,
    }

def analyze_all(history: list[int]) -> str:
    if not history: return "❌ لا توجد بيانات كافية."
    d = get_dynamic(history)
    freq = d["freq"]
    def fmt(nums): return " - ".join([f"{n}({freq.get(n,0)})" for n in nums])
    return "\n".join([
        f"🎯 <b>الفكرة - V400 - كل لون بروحه + ذكي:</b>",
        f"📊 نحسب من آخر {len(d['recent'])} لفة فقط",
        f"\n⚫ <b>الأسود بروحه:</b>",
        f"• عمود 1 = {d['black_cnt'][1]} مرة",
        f"• عمود 2 = {d['black_cnt'][2]} مرة",
        f"• عمود 3 = {d['black_cnt'][3]} مرة",
        f"• 👉 <b>الأسود يحب عمود {d['black_fav_col']} أكثر</b>",
        f"• أقوى أرقام سوداء في عمود {d['black_fav_col']} (نفس العمود اللي يحبه):",
        f"  {fmt(d['black_strong'])}",
        f"\n🔴 <b>الأحمر بروحه:</b>",
        f"• عمود 1 = {d['red_cnt'][1]} مرة",
        f"• عمود 2 = {d['red_cnt'][2]} مرة",
        f"• عمود 3 = {d['red_cnt'][3]} مرة",
        f"• 👉 <b>الأحمر يحب عمود {d['red_fav_col']} أكثر</b>",
        f"• أقوى أرقام حمراء في عمود {d['red_fav_col']} (نفس العمود اللي يحبه):",
        f"  {fmt(d['red_strong'])}",
        f"\n<b>القاعدة:</b>",
        f"✅ إذا طاح رقم من القوي، العب على قائمة لونه",
        f"❌ إذا طاح رقم مو من القوي، لا تلعب",
        f"🔄 إذا تغير العمود اللي يحبه اللون، البوت يغير القائمة بنفسه",
    ])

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
    return (f"<b>بوت الروليت — {BOT_VERSION}</b>\n\n• الفكرة - كل لون بروحه + ذكي:\n  ⚫ الأسود بروحه: يحسب عموده المفضل من آخر 100\n  🔴 الأحمر بروحه: يحسب عموده المفضل من آخر 100\n  الأرقام على نفس العمود اللي يحبه لونها\n  إذا تغير العمود، البوت يغير القائمة بنفسه\n\n  ✅ إذا طاح رقم من القوي، العب على قائمة لونه\n  ❌ إذا طاح رقم مو من القوي، لا تلعب\n\n<b>الألوان 🎨:</b>\n🔴 أحمر - ⚫ أسود - 🟢 صفر\n\n<b>العلامة الخضرا 🟢:</b>\nاذا طلعت علامة خضرا، ارسل الرقم مع x\nمثال: 28x\n\n<b>الاستخدام:</b>\n1) أرسل السجل كاملاً\n2) بعدها كل لفة كرقم واحد\n3) /status = القايمة القوية الحالية\n\n/start /status /help")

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
    history_before = json.loads(user["history"])
    if len(history_before) < 10:
        send(chat_id, f"⚠️ {BOT_VERSION}: أرسل السجل أولاً."); return
    if is_green: send_green_alert(chat_id, number)

    before = get_dynamic(history_before)
    history = history_before + [number]
    save_user(chat_id, history=history, loss_streak=0, pending_avoid=[])
    after = get_dynamic(history)

    color = get_color(number)
    is_strong = False
    strong_list = []
    fav_col = 0
    if color == "BLACK" and number in before["black_strong"]:
        is_strong = True; strong_list = before["black_strong"]; fav_col = before["black_fav_col"]
    elif color == "RED" and number in before["red_strong"]:
        is_strong = True; strong_list = before["red_strong"]; fav_col = before["red_fav_col"]

    changed_col = (before["black_fav_col"] != after["black_fav_col"]) or (before["red_fav_col"] != after["red_fav_col"])
    changed_list = (before["black_strong"] != after["black_strong"]) or (before["red_strong"] != after["red_strong"])

    msg = f"{format_number_with_line(number)}\n✅ تم تسجيل {number}\n📚 المجموع: {len(history)}"

    if is_strong:
        nums_txt = " - ".join([str(n) for n in strong_list])
        msg += f"\n\n✅✅✅✅✅✅✅✅\n<b>✅ {number} موجود في أقوى أرقام {get_color_ar(color)} - العب!</b>\n✅✅✅✅✅✅✅✅\n{format_number_with_line(number)}\n"
        msg += f"• <b>الرقم اللي طاح: {number} - موجود في القوي ✅</b>\n"
        msg += f"• <b>{get_color_ar(color)} يحب عمود {fav_col}</b>\n"
        msg += f"• 👉 <b>العب على أقوى أرقام {get_color_ar(color)} في عمود {fav_col}:</b>\n  {nums_txt}\n"
        msg += f"\n⚡ <b>العب الحين على اللفة الجاية</b>"
    else:
        msg += f"\n\n❌❌❌❌❌❌❌❌\n<b>❌ {number} مو موجود في القوي - لا تلعب</b>\n❌❌❌❌❌❌❌❌\n{format_number_with_line(number)}\n"
        msg += f"• <b>الرقم اللي طاح: {number} - مو من الأرقام القوية، أو مو في العمود اللي يحبه لونه</b>\n"
        msg += f"• 👉 <b>لا تلعب، انتظر اللفة الجاية</b>\n"
        if color == "BLACK":
            msg += f"• ⚫ الأسود يحب عمود {after['black_fav_col']}، والقوي: {' - '.join([str(n) for n in after['black_strong']])}\n"
        elif color == "RED":
            msg += f"• 🔴 الأحمر يحب عمود {after['red_fav_col']}، والقوي: {' - '.join([str(n) for n in after['red_strong']])}\n"

    if changed_col or changed_list:
        msg += f"\n\n🔄 <b>البوت انتبه - تغير!</b>\n"
        if before["black_fav_col"] != after["black_fav_col"]:
            msg += f"⚫ الأسود كان يحب عمود {before['black_fav_col']}، الحين يحب عمود {after['black_fav_col']}\n"
        if before["red_fav_col"] != after["red_fav_col"]:
            msg += f"🔴 الأحمر كان يحب عمود {before['red_fav_col']}، الحين يحب عمود {after['red_fav_col']}\n"
        msg += f"⚫ القوي الجديد (عمود {after['black_fav_col']}): {' - '.join([str(n) for n in after['black_strong']])}\n"
        msg += f"🔴 القوي الجديد (عمود {after['red_fav_col']}): {' - '.join([str(n) for n in after['red_strong']])}\n"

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
