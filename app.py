# -*- coding: utf-8 -*-
"""Roulette bot — V506 (كبير 4 سوده + صغير 4 سوده + وسط 4 حمرا ما تحب ترجع لمربعها خلال 125)."""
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

BOT_VERSION = "V506"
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
WINDOW = 125  # V506 - نحسب من آخر 125 لفة فقط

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

# ===== V506 - كبير 4 سوده + صغير 4 سوده + وسط 4 حمرا =====
# المربعات المطلوبة:
# كبير (3) = أسود BLACK فقط، 4 ارقام
# صغير (1) = أسود BLACK فقط، 4 ارقام
# وسط (2) = أحمر RED فقط، 4 ارقام
WANTED = {
    3: ("BLACK", 4),  # كبير - سوده
    1: ("BLACK", 4),  # صغير - سوده
    2: ("RED", 4),    # وسط - حمرا
}

def get_dynamic(history: list[int]):
    recent = history[-WINDOW:] if len(history) > WINDOW else history
    freq = {}
    for n in recent: freq[n] = freq.get(n, 0) + 1

    # لكل رقم: كم مرة رجع لمربعه في اللفة اللي بعده
    trans = {}
    for i in range(len(recent) - 1):
        cur = recent[i]
        nxt = recent[i + 1]
        d_cur = get_dozen(cur)
        d_nxt = get_dozen(nxt)
        if d_cur == 0:
            continue
        if cur not in trans:
            trans[cur] = {"return": 0, "total": 0}
        trans[cur]["total"] += 1
        if d_nxt == d_cur:
            trans[cur]["return"] += 1

    # من كل مربع، ناخذ 4 ارقام باللون المطلوب، اقل حب للرجوع لمربعها
    groups = {}
    all_triggers = {}
    for d, (color, count) in WANTED.items():
        scored = []
        for n in get_dozen_numbers(d):
            # فلتر اللون
            if color == "BLACK" and n not in BLACK_NUMBERS:
                continue
            if color == "RED" and n not in RED_NUMBERS:
                continue
            t = trans.get(n, {"return": 0, "total": 0})
            total = t["total"]
            ret = t["return"]
            if total < 2:
                ratio = 1.0
            else:
                ratio = ret / total if total else 1.0
            scored.append((n, ret, total, ratio, color))
        # اقل نسبة رجوع اولاً، ثم اكثر تكراراً
        scored.sort(key=lambda x: (x[3], -x[2], x[0]))
        top = scored[:count]
        groups[d] = top
        for n, ret, total, ratio, color in top:
            all_triggers[n] = {"dozen": d, "return": ret, "total": total, "ratio": ratio, "color": color}

    return {
        "recent": recent, "freq": freq, "trans": trans,
        "groups": groups, "triggers": all_triggers,
        "trigger_list": list(all_triggers.keys()),
        "top5": list(all_triggers.keys()),
        "loved_cols": [], "hated_col": None,
        "breaker": None, "clean": True,
        "black_strong": list(all_triggers.keys()), "red_strong": list(all_triggers.keys()),
    }

def analyze_all(history: list[int]) -> str:
    if not history: return "❌ لا توجد بيانات كافية."
    d = get_dynamic(history)
    lines = [
        f"🎯 <b>الفكرة - V506 - خلال 125:</b>",
        f"📊 نحسب من آخر {len(d['recent'])} لفة فقط",
    ]
    # ترتيب العرض: كبير، صغير، وسط
    for dozen in [3, 1, 2]:
        name = get_dozen_name(dozen)
        rng = get_dozen_range(dozen)
        color, _ = WANTED[dozen]
        color_ar = "⚫ سوده" if color == "BLACK" else "🔴 حمرا"
        lines.append(f"\n<b>مربع {name} ({rng}) - 4 {color_ar} ما تحب ترجع لـ {name}:</b>")
        for n, ret, total, ratio, _c in d["groups"][dozen]:
            lines.append(f"• <b>{n}</b> {color_ar} - طاح {total} مرة، رجع لمربعه {ret} مرة فقط ({int(ratio*100)}% رجوع) - ما يحب يرجع")
    lines.append(f"\n<b>المجموع: 12 رقم (4 + 4 + 4)</b>")
    lines.append(f"\n<b>القاعدة:</b>")
    lines.append(f"✅ طاح رقم من الـ 4 سوده حق الكبير 👉 العب على <b>صغير + وسط (1-24)</b> - مو كبير")
    lines.append(f"✅ طاح رقم من الـ 4 سوده حق الصغير 👉 العب على <b>وسط + كبير (13-36)</b> - مو صغير")
    lines.append(f"✅ طاح رقم من الـ 4 حمرا حق الوسط 👉 العب على <b>صغير + كبير (1-12 و 25-36)</b> - مو وسط")
    lines.append(f"❌ إذا طاح رقم مو من الـ 12، لا تلعب")
    lines.append(f"🔄 إذا تغيرت الـ 4 أو تغير المربع، البوت يغيرهم بنفسه")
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
    return (f"<b>بوت الروليت — {BOT_VERSION}</b>\n\n• الفكرة - 4 + 4 + 4 ما تحب ترجع لمربعها خلال 125:\n  🎯 مربع كبير = 25-36 👉 4 سوده\n  🎯 مربع صغير = 1-12 👉 4 سوده\n  🎯 مربع وسط = 13-24 👉 4 حمرا\n  🔍 من كل مربع ناخذ 4 باللون المطلوب اقل رجوع لمربعها\n  ✅ إذا طاح واحد من الـ 12، العب على المربعين الثانيين\n  مثال: طاح 31 (كبير أسود) 👉 العب على صغير + وسط\n  ❌ إذا طاح رقم مو من الـ 12، لا تلعب\n\n<b>الألوان 🎨:</b>\n🔴 أحمر - ⚫ أسود - 🟢 صفر\n\n<b>العلامة الخضرا 🟢:</b>\nاذا طلعت علامة خضرا، ارسل الرقم مع x\nمثال: 28x\n\n<b>الاستخدام:</b>\n1) أرسل السجل كاملاً (125 رقم)\n2) بعدها كل لفة كرقم واحد\n3) /status = الـ 12 والمربعات الحالية\n\n/start /status /help")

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

    before = get_dynamic(history_before)
    history = history_before + [number]
    save_user(chat_id, history=history, loss_streak=0, pending_avoid=[])
    after = get_dynamic(history)

    info = before["triggers"].get(number)
    is_trigger = info is not None
    msg = f"{format_number_with_line(number)}\n✅ تم تسجيل {number}\n📚 المجموع: {len(history)}"

    if is_trigger:
        d = info["dozen"]
        name = get_dozen_name(d)
        color_ar = "⚫ أسود" if info["color"] == "BLACK" else "🔴 أحمر"
        others = [x for x in [1, 2, 3] if x != d]
        others_str = " + ".join([f"{get_dozen_name(x)} ({get_dozen_range(x)})" for x in others])
        msg += f"\n\n✅✅✅✅✅✅✅✅\n<b>✅ {number} موجود في الـ 4 حق مربع {name} - {color_ar} ما يحب يرجع - العب!</b>\n✅✅✅✅✅✅✅✅\n{format_number_with_line(number)}\n"
        msg += f"• <b>الرقم اللي طاح: {number} - {color_ar} - مربعه {name} ({get_dozen_range(d)})، بس ما يحب يرجع له ❤️</b>\n"
        msg += f"• طاح {info['total']} مرة، رجع لمربعه {info['return']} مرة فقط ({int(info['ratio']*100)}%)\n"
        msg += f"• 👉 <b>العب الحين على: {others_str}</b>\n"
        msg += f"\n⚡ <b>العب الحين على اللفة الجاية - مو {name}</b>"
    else:
        msg += f"\n\n❌❌❌❌❌❌❌❌\n<b>❌ {number} مو من الـ 12 - لا تلعب</b>\n❌❌❌❌❌❌❌❌\n{format_number_with_line(number)}\n"
        msg += f"• <b>الرقم اللي طاح: {number} - مو من الـ 12</b>\n"
        msg += f"• 👉 <b>لا تلعب، انتظر اللفة الجاية</b>\n"
        for dozen in [3, 1, 2]:
            color_ar = "⚫ سوده" if WANTED[dozen][0] == "BLACK" else "🔴 حمرا"
            lst = " - ".join([str(x[0]) for x in after["groups"][dozen]])
            msg += f"• {get_dozen_name(dozen)} {color_ar}: {lst}\n"

    if before["trigger_list"] != after["trigger_list"]:
        msg += f"\n\n🔄 <b>البوت انتبه - تغير!</b>\n"
        for dozen in [3, 1, 2]:
            color_ar = "⚫ سوده" if WANTED[dozen][0] == "BLACK" else "🔴 حمرا"
            lst = " - ".join([str(x[0]) for x in after["groups"][dozen]])
            msg += f"🎯 {get_dozen_name(dozen)} {color_ar}: {lst}\n"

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
