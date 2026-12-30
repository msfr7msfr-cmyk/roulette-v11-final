# -*- coding: utf-8 -*-
"""Roulette bot — V514 (العدو طاح 10 مرات ولا مرة راح على الاخوان)."""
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

BOT_VERSION = "V514"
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
NEED = 10  # لازم 10 مرات طاح العدو ولا مرة بعده راح على الاخوان

# ===== V514 - الاخوان والعدو =====
# اخوان 1: 25 - 28 - 31 - 34
# اخوان 2: 3 - 6 - 9 - 12
BROTHER_1 = [25, 28, 31, 34]
BROTHER_2 = [3, 6, 9, 12]
BROTHERS = BROTHER_1 + BROTHER_2
BROTHERS_SET = set(BROTHERS)

# العدو - كل 4 بروحهم - من الروليت الحقيقية 36 رقم
ENEMIES = {
    1: [1, 4, 7, 10],
    2: [13, 16, 19, 22],
    3: [2, 5, 8, 11],
    4: [14, 17, 20, 23],
    5: [26, 29, 32, 35],
    6: [15, 18, 21, 24],
    7: [27, 30, 33, 36],
}
ENEMIES_SET = {k: set(v) for k, v in ENEMIES.items()}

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
    if d == 1: return "صغير"
    if d == 2: return "وسط"
    if d == 3: return "كبير"
    return "صفر"
def get_dozen_range(d: int) -> str:
    if d == 1: return "1-12"
    if d == 2: return "13-24"
    if d == 3: return "25-36"
    return "0"
def get_dozen_numbers(d: int):
    if d == 1: return list(range(1, 13))
    if d == 2: return list(range(13, 25))
    return list(range(25, 37))
def get_column(n: int) -> int:
    if n == 0: return 0
    if n in COL1: return 1
    if n in COL2: return 2
    return 3
def get_column_numbers(c: int):
    if c == 1: return COL1
    if c == 2: return COL2
    return COL3
def format_number_with_line(n: int) -> str:
    return f"{get_color_ar(get_color(n))} <b>{n}</b>\n{get_color_line(n)}"

def get_group_name(n: int) -> str:
    if n in BROTHER_1: return "اخوان 1"
    if n in BROTHER_2: return "اخوان 2"
    for k, v in ENEMIES.items():
        if n in v: return f"عدو {k}"
    return "صفر"

# ===== V514 =====
# لكل عدو: نحسب سلسلة متتالية - طاح العدو وبعده ما جا اخوان
# اذا بعده جا اخوان 1 او 2 -> نصفر العد
# اذا وصل 10 -> تنبيه: عدو X طاح 10 مرات ولا مرة راح حق الاخوان 1 او 2

def get_streaks(history: list[int]):
    streaks = {}
    for k, s in ENEMIES_SET.items():
        streak = 0
        total = 0
        went = 0
        # نمشي على السجل بالترتيب، بس نحسب مرات هالعدو
        for i in range(len(history) - 1):
            if history[i] in s:
                total += 1
                if history[i + 1] in BROTHERS_SET:
                    went += 1
                    streak = 0  # راح على الاخوان - نصفر
                else:
                    streak += 1  # ما راح على الاخوان
        streaks[k] = {"streak": streak, "total": total, "went": went, "not_went": total - went}
    return streaks

def get_dynamic(history: list[int]):
    streaks = get_streaks(history)
    # الاعداء اللي وصلوا 10
    alerted = [k for k, v in streaks.items() if v["streak"] >= NEED]
    return {
        "recent": history, "freq": {}, "trans": {}, "stats": {},
        "streaks": streaks, "alerted": alerted,
        "qualified": alerted, "waiting": [], "deleted": [],
        "groups": {}, "triggers": {}, "trigger_list": alerted,
        "top5": alerted, "loved_cols": [], "hated_col": None,
        "breaker": None, "clean": True,
        "black_strong": [], "red_strong": [],
    }

def format_group_vertical(name: str, nums: list[int]) -> str:
    lines = [f"<b>{name}:</b>"]
    for n in nums:
        lines.append(f"{n}")
    return "\n".join(lines)

def analyze_all(history: list[int]) -> str:
    if not history: return "❌ لا توجد بيانات كافية."
    d = get_dynamic(history)
    streaks = d["streaks"]
    lines = [
        f"🎯 <b>الفكرة - V514 - العدو طاح 10 مرات ولا مرة راح على الاخوان:</b>",
        f"📚 السجل: {len(history)} لفة",
        f"",
        f"<b>اخوان 1:</b>",
        f"25",
        f"28",
        f"31",
        f"34",
        f"",
        f"<b>اخوان 2:</b>",
        f"3",
        f"6",
        f"9",
        f"12",
        f"",
        f"<b>وضع الأعداء الحين:</b>",
    ]
    for k in range(1, 8):
        v = streaks[k]
        nums_str = " - ".join([str(x) for x in ENEMIES[k]])
        if v["streak"] >= NEED:
            lines.append(f"🚨 <b>عدو {k}: {nums_str}</b> - طاح {v['streak']} مرات متتالية ولا مرة راح على الاخوان 👉 <b>تنبيه!</b>")
        else:
            lines.append(f"• <b>عدو {k}: {nums_str}</b> - سلسلة بدون اخوان: {v['streak']} / {NEED} - طاح كله {v['total']} مرة، راح على الاخوان {v['went']} مرة")

    if d["alerted"]:
        lines.append(f"\n<b>🚨 الأعداء اللي وصلوا 10:</b>")
        for k in d["alerted"]:
            lines.append(f"• عدو {k} طاح {streaks[k]['streak']} مرات ولا مرة راح حق الاخوان 1 او 2")
    else:
        lines.append(f"\n<b>✅ ما في عدو وصل 10 الحين</b>")

    lines.append(f"\n<b>القاعدة:</b>")
    lines.append(f"✅ اذا طاح عدو وبعده جا اخوان 1 او 2 👉 نصفر عده")
    lines.append(f"❌ اذا طاح عدو 10 مرات متتالية ولا مرة بعده جا اخوان 👉 تنبيه")
    return "\n".join(lines)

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
    return (f"<b>بوت الروليت — {BOT_VERSION}</b>\n\n• الفكرة - العدو طاح 10 مرات ولا مرة راح على الاخوان:\n"
        f"  👥 اخوان 1: 25 - 28 - 31 - 34\n"
        f"  👥 اخوان 2: 3 - 6 - 9 - 12\n"
        f"  ⚔️ عدو 1: 1 - 4 - 7 - 10\n"
        f"  ⚔️ عدو 2: 13 - 16 - 19 - 22\n"
        f"  ⚔️ عدو 3: 2 - 5 - 8 - 11\n"
        f"  ⚔️ عدو 4: 14 - 17 - 20 - 23\n"
        f"  ⚔️ عدو 5: 26 - 29 - 32 - 35\n"
        f"  ⚔️ عدو 6: 15 - 18 - 21 - 24\n"
        f"  ⚔️ عدو 7: 27 - 30 - 33 - 36\n\n"
        f"  🎯 اذا طاح عدو وبعده جا اخوان 👉 نصفر عده\n"
        f"  🚨 اذا طاح عدو 10 مرات متتالية ولا مرة بعده جا اخوان 👉 تنبيه\n\n"
        f"<b>الألوان 🎨:</b>\n🔴 أحمر - ⚫ أسود - 🟢 صفر\n\n"
        f"<b>العلامة الخضرا 🟢:</b>\nاذا طلعت علامة خضرا، ارسل الرقم مع x\nمثال: 28x\n\n"
        f"<b>الاستخدام:</b>\n1) أرسل السجل كاملاً\n2) بعدها كل لفة كرقم واحد\n3) /status = وضع كل الأعداء\n\n/start /status /help")

def send_green_alert(chat_id: str, green_num: int):
    mention = f"@{MENTION_USER} " if MENTION_USER else ""
    dz = get_dozen(green_num); dz_name = get_dozen_name(dz) if dz != 0 else "صفر"; dz_ex = get_dozen_range(dz) if dz != 0 else ""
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

    before_streaks = get_streaks(history_before)
    history = history_before + [number]
    save_user(chat_id, history=history, loss_streak=0, pending_avoid=[])
    after_streaks = get_streaks(history)

    group = get_group_name(number)
    msg = f"{format_number_with_line(number)}\n✅ تم تسجيل {number}\n📚 المجموع: {len(history)}\n👥 مجموعته: <b>{group}</b>"

    # شنو صار في اللفة اللي قبلها؟ اللفة اللي قبلها كانت عدو؟ وراحت على اخوان ولا لا؟
    prev_num = history_before[-1] if history_before else None
    if prev_num is not None:
        prev_group = get_group_name(prev_num)
        if "عدو" in prev_group:
            if number in BROTHERS_SET:
                msg += f"\n\n✅ <b>{prev_num} ({prev_group}) 👉 {number} (اخوان) - راح على الاخوان! صفرنا عد {prev_group}</b>"
            else:
                # كم صارت سلسلته الحين؟
                k = int(prev_group.split()[-1])
                msg += f"\n\n❌ <b>{prev_num} ({prev_group}) 👉 {number} (مو اخوان) - ما راح على الاخوان - سلسلته صارت {after_streaks[k]['streak']} / {NEED}</b>"

    # تنبيهات جديدة وصلت 10
    new_alerts = []
    for k in range(1, 8):
        if after_streaks[k]["streak"] >= NEED and before_streaks[k]["streak"] < NEED:
            new_alerts.append(k)
    if new_alerts:
        for k in new_alerts:
            nums_str = " - ".join([str(x) for x in ENEMIES[k]])
            msg += f"\n\n🚨🚨🚨🚨🚨🚨🚨🚨\n<b>🚨 عدو {k} طاح 10 مرات ولا مرة راح حق الاخوان 1 او 2!</b>\n🚨🚨🚨🚨🚨🚨🚨🚨\n<b>عدو {k}:</b>\n"
            for n in ENEMIES[k]:
                msg += f"{n}\n"
            msg += f"طاح {after_streaks[k]['streak']} مرات متتالية، ولا مرة بعده جا اخوان\n"
    else:
        # اذا في عدو لسه واصل 10 من قبل، نذكره
        still = [k for k in range(1, 8) if after_streaks[k]["streak"] >= NEED]
        if still:
            for k in still:
                msg += f"\n\n🚨 <b>عدو {k} لسه واصل {after_streaks[k]['streak']} مرات بدون اخوان</b>"

    # وضع كل الأعداء باختصار
    msg += f"\n\n<b>وضع الأعداء:</b>"
    for k in range(1, 8):
        v = after_streaks[k]
        mark = "🚨" if v["streak"] >= NEED else "•"
        msg += f"\n{mark} عدو {k}: {v['streak']} / {NEED}"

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
