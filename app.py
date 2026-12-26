# -*- coding: utf-8 -*-
"""Roulette bot — V395 (250 Spins, Top 15 numbers -> 1 best Column OR Dozen)."""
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

BOT_VERSION = "V395"
TOKEN = os.getenv("BOT_TOKEN", "").strip()
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "").strip()
DB_FILE = os.getenv("DATABASE_PATH", "roulette.sqlite3")
PORT = int(os.getenv("PORT", "5000"))
WINDOW = 250
TOP_N = 15
MENTION_USER = os.getenv("MENTION_USER", "").strip()

app = Flask(__name__)
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
log = logging.getLogger("roulette_bot")
HTTP = requests.Session()

RED_NUMBERS = {1, 3, 5, 7, 9, 12, 14, 16, 18, 19, 21, 23, 25, 27, 30, 32, 34, 36}
BLACK_NUMBERS = {2, 4, 6, 8, 10, 11, 13, 15, 17, 20, 22, 24, 26, 28, 29, 31, 33, 35}

COL1 = {1, 4, 7, 10, 13, 16, 19, 22, 25, 28, 31, 34}
COL2 = {2, 5, 8, 11, 14, 17, 20, 23, 26, 29, 32, 35}
COL3 = {3, 6, 9, 12, 15, 18, 21, 24, 27, 30, 33, 36}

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
def get_column_name(c: int) -> str:
    if c == 1: return "الأول"
    if c == 2: return "الثاني"
    if c == 3: return "الثالث"
    return ""
def get_column_example(c: int) -> str:
    if c == 1: return "1-4-7-10-13-16-19-22-25-28-31-34"
    if c == 2: return "2-5-8-11-14-17-20-23-26-29-32-35"
    if c == 3: return "3-6-9-12-15-18-21-24-27-30-33-36"
    return ""
def format_number_with_line(n: int) -> str:
    return f"{get_color_ar(get_color(n))} <b>{n}</b>\n{get_color_line(n)}"

# ================= الفكرة الجديدة - V395 =================
# 1. من آخر 250 لفة، نطلع أقوى 15 رقم (أكثر 15 رقم طاحوا)
# 2. إذا طلع واحد من هالـ 15، اللي بعده وين يروح؟
# 3. نختار بس واحد، الأقوى فيهم: يا مربع واحد، يا عمود واحد
#    نحسب: أفضل عمود كم مرة؟ أفضل مربع كم مرة؟ ونختار الأعلى نسبة
#    مثال: مربع 2 = 42 مرة، عمود 2 = 39 مرة -> نختار مربع 2 فقط
# 4. التنبيه: إذا طاح واحد من الـ 15، ننبه: العب على المربع / العمود اللي بعده
def get_top15(history: list[int]):
    recent = history[-WINDOW:] if len(history) >= WINDOW else history[:]
    freq = {}
    last_idx = {}
    for i, n in enumerate(recent):
        freq[n] = freq.get(n, 0) + 1
        last_idx[n] = i
    # ترتيب: الأكثر تكرار، وإذا تعادلوا الأجدد أولا
    sorted_nums = sorted(freq.items(), key=lambda x: (-x[1], -last_idx[x[0]]))
    top = [n for n, c in sorted_nums[:TOP_N]]
    return top, freq, recent

def get_best_target(history: list[int]):
    top, freq, recent = get_top15(history)
    if not top:
        return None
    top_set = set(top)
    pairs = []  # (A من الـ 15، B اللي بعده مباشرة)
    for i in range(len(recent) - 1):
        if recent[i] in top_set:
            pairs.append((recent[i], recent[i+1]))
    if not pairs:
        return None
    # نحسب اللي بعده: العمود والمربع - نستبعد الصفر
    col_count = {1: 0, 2: 0, 3: 0}
    doz_count = {1: 0, 2: 0, 3: 0}
    valid = 0
    for a, b in pairs:
        if b == 0:
            continue
        valid += 1
        col_count[get_column(b)] += 1
        doz_count[get_dozen(b)] += 1
    if valid == 0:
        return None
    best_col = max(col_count.items(), key=lambda x: x[1])
    best_doz = max(doz_count.items(), key=lambda x: x[1])
    # نختار الأقوى: اللي نسبته أعلى
    # إذا تعادلوا، نختار المربع لأنه أقوى عادة
    if best_doz[1] >= best_col[1]:
        kind = "dozen"
        target = best_doz[0]
        count = best_doz[1]
    else:
        kind = "column"
        target = best_col[0]
        count = best_col[1]
    pct = round(count * 100 / valid, 1) if valid else 0
    return {
        "top": top, "freq": freq, "pairs": pairs, "valid": valid,
        "col_count": col_count, "doz_count": doz_count,
        "best_col": best_col, "best_doz": best_doz,
        "kind": kind, "target": target, "count": count, "pct": pct,
    }

def format_target(data) -> str:
    if data["kind"] == "dozen":
        return f"المربع {get_dozen_name(data['target'])} ({get_dozen_example(data['target'])})"
    return f"العمود {get_column_name(data['target'])} ({get_column_example(data['target'])})"

def format_analysis(history: list[int]) -> str:
    data = get_best_target(history)
    if not data:
        return "❌ لا توجد بيانات كافية."
    top_txt = " - ".join([f"{n} ({data['freq'][n]} مرة)" for n in data["top"]])
    lines = [
        f"🎯 <b>الفكرة الجديدة - أقوى 15 رقم في 250 لفة -> مربع واحد أو عمود واحد فقط:</b>",
        f"\n<b>أقوى 15 رقم:</b>\n{top_txt}",
        f"\n<b>إذا طلع واحد منهم، اللي بعده وين راح؟ (من {len(data['pairs'])} مرة، بدون الصفر: {data['valid']} مرة):</b>",
        f"• المربع: الأول {data['doz_count'][1]} مرة - الثاني {data['doz_count'][2]} مرة - الثالث {data['doz_count'][3]} مرة",
        f"• العمود: الأول {data['col_count'][1]} مرة - الثاني {data['col_count'][2]} مرة - الثالث {data['col_count'][3]} مرة",
        f"\n✅ <b>الأقوى هو بس واحد: {format_target(data)}</b>",
        f"  طاح {data['count']} مرة من {data['valid']} ({data['pct']}%)",
        f"\n👉 <b>إذا طاح واحد من أقوى 15 رقم، العب على: {format_target(data)} بعده</b>",
        f"\n⚠️ العب على اللفة الجاية بس، لأن اللي بعد الرقم القوي للحين ما طاح.",
    ]
    return "\n".join(lines)

def analyze_all(history: list[int]) -> str:
    if not history:
        return "❌ لا توجد بيانات كافية."
    return format_analysis(history)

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
    return (f"<b>بوت الروليت — {BOT_VERSION}</b>\n\n• الفكرة الجديدة:\n  1) من آخر 250 لفة، نطلع أقوى 15 رقم (أكثر 15 رقم طاحوا)\n  2) إذا طلع واحد منهم، اللي بعده وين يروح؟\n  3) نختار بس واحد، الأقوى: يا مربع واحد، يا عمود واحد\n  مثال: المربع الثاني 13-24\n\n• التنبيه الصح:\n  لما واحد من أقوى 15 رقم يطيح، يجيك تنبيه: العب على المربع / العمود بعده\n  لأن اللي بعده للحين ما طاح\n\n<b>الألوان 🎨:</b>\n🔴 أحمر - ⚫ أسود - 🟢 صفر\n<b>المربع 📦:</b>\nالأول 1-12 - الثاني 13-24 - الثالث 25-36\n<b>العمود ↕️:</b>\nالأول - الثاني - الثالث\n\n<b>العلامة الخضرا 🟢:</b>\nاذا طلعت علامة خضرا، ارسل الرقم مع x\nمثال: 28x\n\n<b>الاستخدام:</b>\n1) أرسل السجل كاملاً\n2) بعدها كل لفة كرقم واحد\n3) /status = القايمة الكاملة\n\n/start /status /help")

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

    # ===== التنبيه الأساسي: الرقم اللي طاح الحين من أقوى 15؟ =====
    # نحسب أقوى 15 والهدف من السجل القديم، قبل ما نضيف الرقم الجديد
    data = get_best_target(history)
    is_top = data is not None and number in data["top"]

    history.append(number)
    save_user(chat_id, history=history, loss_streak=0, pending_avoid=[])

    msg = f"{format_number_with_line(number)}\n✅ تم تسجيل {number}\n📚 المجموع: {len(history)}"

    if is_top and data is not None:
        msg += f"\n\n🎯🎯🎯🎯🎯🎯🎯🎯\n<b>🎯 تنبيه! {number} طاح الحين - هو من أقوى 15 رقم - العب بعده!</b>\n🎯🎯🎯🎯🎯🎯🎯🎯\n{format_number_with_line(number)}\n"
        msg += f"• <b>{number} من أقوى 15 رقم</b> ({data['freq'].get(number, 0)} مرة في آخر 250)\n"
        msg += f"• 👉 <b>العب على: {format_target(data)} بعده</b>\n"
        msg += f"  (طاح {data['count']} مرة من {data['valid']} - {data['pct']}%)\n"
        msg += f"\n⚡ <b>العب الحين على اللفة الجاية، لأن اللي بعد {number} للحين ما طاح</b>"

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
