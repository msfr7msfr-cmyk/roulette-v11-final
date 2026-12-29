# -*- coding: utf-8 -*-
"""Roulette bot — V502 (اقوى 5 + عمودين محبوبين + عمود مكروه + الكاسر)."""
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

BOT_VERSION = "V502"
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
WINDOW = 190  # V502 - نحسب من آخر 190 لفة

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

# ===== V502 - أقوى 5 + عمودين محبوبين + عمود مكروه + الكاسر =====
def get_dynamic(history: list[int]):
    recent = history[-WINDOW:] if len(history) > WINDOW else history
    freq = {}
    for n in recent: freq[n] = freq.get(n, 0) + 1

    # آخر ظهور لكل رقم (الأحدث أولاً) عشان نكسر التعادل
    last_pos = {}
    for i, n in enumerate(reversed(recent)):
        if n not in last_pos:
            last_pos[n] = i

    # أقوى 5 على كل الطاولة، بدون لون وبدون عمود
    # نستثني صفر من أقوى 5، لأنه ما له عمود
    ranked = sorted(
        [(n, c) for n, c in freq.items() if n != 0],
        key=lambda x: (-x[1], last_pos.get(x[0], 999))
    )
    top5 = [n for n, c in ranked[:5]]
    top5_with_count = ranked[:5]

    # توزيع أقوى 5 على الأعمدة
    col_count = {1: 0, 2: 0, 3: 0}
    col_nums = {1: [], 2: [], 3: []}
    for n, c in top5_with_count:
        cc = get_column(n)
        if cc == 0:
            continue
        col_count[cc] += 1
        col_nums[cc].append(n)

    # العمود المكروه = أقل عمود في أقوى 5
    hated_col = min(col_count, key=lambda k: col_count[k])
    loved_cols = [k for k in [1, 2, 3] if k != hated_col]

    # الرقم الكاسر: إذا العمود المكروه فيه رقم واحد بس
    breaker = None
    clean = True
    if col_count[hated_col] == 1:
        clean = False
        breaker = col_nums[hated_col][0]
    elif col_count[hated_col] == 0:
        clean = True
        breaker = None

    # أقوى 4 الحقيقيين بدون الكاسر
    top4_real = [n for n in top5 if n != breaker] if breaker is not None else list(top5)

    return {
        "recent": recent, "freq": freq,
        "top5": top5, "top5_with_count": top5_with_count,
        "top4_real": top4_real,
        "col_count": col_count, "col_nums": col_nums,
        "loved_cols": loved_cols, "hated_col": hated_col,
        "breaker": breaker, "clean": clean,
        # للتوافق مع الكود القديم
        "black_fav_col": loved_cols[0], "red_fav_col": loved_cols[1],
        "black_strong": top5, "red_strong": top5,
        "black_cnt": col_count, "red_cnt": col_count,
    }

def analyze_all(history: list[int]) -> str:
    if not history: return "❌ لا توجد بيانات كافية."
    d = get_dynamic(history)
    freq = d["freq"]
    def fmt(nums): return " - ".join([f"{n}({freq.get(n,0)})" for n in nums])
    lines = [
        f"🎯 <b>الفكرة - V502 - أقوى 5 + عمودين محبوبين + عمود مكروه + الكاسر:</b>",
        f"📊 نحسب من آخر {len(d['recent'])} لفة فقط",
        f"\n<b>أقوى 5 أرقام:</b>",
        f"  {fmt(d['top5'])}",
        f"\n<b>توزيع أقوى 5 على الأعمدة:</b>",
        f"• عمود 1 = {d['col_count'][1]} رقم: {' - '.join([str(n) for n in d['col_nums'][1]]) if d['col_nums'][1] else 'ماكو'}",
        f"• عمود 2 = {d['col_count'][2]} رقم: {' - '.join([str(n) for n in d['col_nums'][2]]) if d['col_nums'][2] else 'ماكو'}",
        f"• عمود 3 = {d['col_count'][3]} رقم: {' - '.join([str(n) for n in d['col_nums'][3]]) if d['col_nums'][3] else 'ماكو'}",
        f"\n• 👉 <b>العمودين المحبوبين: عمود {d['loved_cols'][0]} + عمود {d['loved_cols'][1]}</b>",
        f"• 👉 <b>العمود المكروه: عمود {d['hated_col']}</b>",
    ]
    if d["clean"]:
        lines.append(f"\n✅ <b>الفكرة نظيفة، ماكو كاسر</b>")
        lines.append(f"• العب على أقوى 5 كلهم: {fmt(d['top5'])}")
    else:
        lines.append(f"\n⚠️ <b>الرقم الكاسر: {d['breaker']} - انتبه منه!</b>")
        lines.append(f"• {d['breaker']} هو الوحيد اللي راح على عمود {d['hated_col']} من أقوى 5")
        lines.append(f"• أقوى 4 الحقيقيين (بدون الكاسر): {fmt([n for n in d['top5'] if n != d['breaker']])}")
    lines.append(f"\n<b>القاعدة:</b>")
    lines.append(f"✅ إذا طاح رقم من أقوى 5، العب على أقوى 5")
    lines.append(f"❌ إذا طاح رقم مو من أقوى 5، لا تلعب")
    lines.append(f"⚠️ إذا فيه كاسر، انتبه منه، لا تلعب عليه بقوة")
    lines.append(f"🔄 إذا تغير أقوى 5 أو العمود المكروه، البوت يغير القائمة بنفسه")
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
    return (f"<b>بوت الروليت — {BOT_VERSION}</b>\n\n• الفكرة - أقوى 5 + عمودين محبوبين + عمود مكروه + الكاسر:\n  🎯 نحسب أقوى 5 أرقام من آخر 190 لفة\n  📊 أقوى 5 يحبون عمودين، وعمود واحد مكروه\n  ⚠️ إذا عمود فيه رقم واحد بس من أقوى 5، هذا الرقم هو الكاسر، انتبه منه\n\n  ✅ إذا طاح رقم من أقوى 5، العب على أقوى 5\n  ❌ إذا طاح رقم مو من أقوى 5، لا تلعب\n\n<b>الألوان 🎨:</b>\n🔴 أحمر - ⚫ أسود - 🟢 صفر\n\n<b>العلامة الخضرا 🟢:</b>\nاذا طلعت علامة خضرا، ارسل الرقم مع x\nمثال: 28x\n\n<b>الاستخدام:</b>\n1) أرسل السجل كاملاً (190 رقم)\n2) بعدها كل لفة كرقم واحد\n3) /status = القايمة القوية الحالية\n\n/start /status /help")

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

    is_strong = number in before["top5"]
    is_breaker = (before["breaker"] is not None and number == before["breaker"])

    changed_list = (before["top5"] != after["top5"])
    changed_hated = (before["hated_col"] != after["hated_col"])
    changed_breaker = (before["breaker"] != after["breaker"])

    msg = f"{format_number_with_line(number)}\n✅ تم تسجيل {number}\n📚 المجموع: {len(history)}"

    if is_strong:
        nums_txt = " - ".join([str(n) for n in before["top5"]])
        msg += f"\n\n✅✅✅✅✅✅✅✅\n<b>✅ {number} موجود في أقوى 5 - العب!</b>\n✅✅✅✅✅✅✅✅\n{format_number_with_line(number)}\n"
        if is_breaker:
            msg += f"• <b>⚠️ انتبه! {number} هو الرقم الكاسر!</b>\n"
            msg += f"• <b>هو الوحيد اللي راح على العمود المكروه (عمود {before['hated_col']})</b>\n"
            msg += f"• 👉 <b>لا تلعب عليه بقوة، العب على أقوى 4 الحقيقيين:</b>\n  {' - '.join([str(n) for n in before['top4_real']])}\n"
        else:
            msg += f"• <b>الرقم اللي طاح: {number} - موجود في القوي ✅</b>\n"
            msg += f"• <b>العمودين المحبوبين: عمود {before['loved_cols'][0]} + عمود {before['loved_cols'][1]}</b>\n"
            msg += f"• <b>العمود المكروه: عمود {before['hated_col']}</b>\n"
            if before["breaker"] is not None:
                msg += f"• ⚠️ <b>الكاسر: {before['breaker']} - انتبه منه</b>\n"
            msg += f"• 👉 <b>العب على أقوى 5:</b>\n  {nums_txt}\n"
        msg += f"\n⚡ <b>العب الحين على اللفة الجاية</b>"
    else:
        msg += f"\n\n❌❌❌❌❌❌❌❌\n<b>❌ {number} مو موجود في أقوى 5 - لا تلعب</b>\n❌❌❌❌❌❌❌❌\n{format_number_with_line(number)}\n"
        msg += f"• <b>الرقم اللي طاح: {number} - مو من الأرقام القوية</b>\n"
        msg += f"• 👉 <b>لا تلعب، انتظر اللفة الجاية</b>\n"
        msg += f"• 🎯 أقوى 5 الحين: {' - '.join([str(n) for n in after['top5']])}\n"
        if after["breaker"] is not None:
            msg += f"• ⚠️ الكاسر: {after['breaker']} - انتبه منه\n"

    if changed_list or changed_hated or changed_breaker:
        msg += f"\n\n🔄 <b>البوت انتبه - تغير!</b>\n"
        if before["hated_col"] != after["hated_col"]:
            msg += f"🚫 العمود المكروه كان عمود {before['hated_col']}، الحين عمود {after['hated_col']}\n"
        if before["breaker"] != after["breaker"]:
            if after["breaker"] is None:
                msg += f"✅ الكاسر راح، الحين الفكرة نظيفة، ماكو كاسر\n"
            else:
                msg += f"⚠️ الكاسر الجديد: {after['breaker']} - انتبه منه! (كان {before['breaker']})\n"
        msg += f"🎯 أقوى 5 الجدد: {' - '.join([str(n) for n in after['top5']])}\n"
        msg += f"👍 العمودين المحبوبين الجدد: عمود {after['loved_cols'][0]} + عمود {after['loved_cols'][1]}\n"
        msg += f"🚫 العمود المكروه الجديد: عمود {after['hated_col']}\n"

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
