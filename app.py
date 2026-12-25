# -*- coding: utf-8 -*-
"""Roulette bot — V382 (250 Spins, PAIR ONLY gap 1-4, NO direct + Green Alert)."""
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

BOT_VERSION = "V382"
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

# ================= المربع 3 فقط - أزواج: بينهم 1 أو 2 أو 3 أو 4 أرقام، المباشر مرفوض =================
# الزوج = A -> B
# ❌ A , B (مباشر، صفر فاصل) -> مو زوج، ما نبيه
# ✅ A , X , B (بينهم رقم واحد)
# ✅ A , X , Y , B (بينهم رقمين)
# ✅ A , X , Y , Z , B (بينهم 3 أرقام)
# ✅ A , X , Y , Z , W , B (بينهم 4 أرقام، حد أقصى)
# ❌ بينهم 5 أرقام أو أكثر -> مو زوج
# لازم الزوج يتكرر مرتين عشان يدخل المربع
PAIR_MIN = 2
PAIR_MIN_GAP = 1  # أقل شي رقم واحد بينهم
PAIR_MAX_GAP = 4  # حد أقصى 4 أرقام بينهم
def get_pair_counts(history: list[int]):
    recent = history[-WINDOW:] if len(history) >= WINDOW else history[:]
    counts = {}
    for i in range(len(recent)):
        a = recent[i]
        # نشوف اللفات اللي بعد A بفاصل 1 و 2 و 3 و 4 فقط
        # step = 2 يعني بينهم رقم واحد، step = 3 يعني بينهم رقمين، step = 4 يعني بينهم 3 أرقام، step = 5 يعني بينهم 4 أرقام
        # step = 1 (مباشر) ما نحسبه
        next_bs = set()
        for step in (2, 3, 4, 5):
            if i + step < len(recent):
                next_bs.add(recent[i + step])
        for b in next_bs:
            pair = (a, b)
            counts[pair] = counts.get(pair, 0) + 1
    return counts
def get_pair_square(history: list[int]):
    counts = get_pair_counts(history)
    out = []
    for (a, b), cnt in sorted(counts.items()):
        if cnt >= PAIR_MIN:
            out.append((a, b, cnt))
    out.sort(key=lambda x: x[2], reverse=True)
    return out
def format_pair_square(history: list[int]) -> str:
    square = get_pair_square(history)
    lines = [
        f"🔗 <b>المربع 3 - أزواج - بينهم 1 أو 2 أو 3 أو 4 أرقام - تكررت مرتين+:</b>",
        "الزوج = A -> B : لازم بينهم رقم على الأقل، وحد أقصى 4 أرقام، المباشر مرفوض"
    ]
    if not square:
        lines.append("❌ فاضي - مافي زوج تكرر مرتين للحين")
    else:
        for a, b, cnt in square:
            b_color = get_color(b)
            b_size = get_size(b)
            lines.append(f"{format_number_with_line(a)} ➡️ {format_number_with_line(b)}\n• الزوج <b>{a} -> {b}</b> تكرر <b>{cnt} مرات</b>\n• يحب: {get_color_ar(b_color)} + {get_size_ar(b_size)}")
    return "\n".join(lines)

def analyze_all(history: list[int]) -> str:
    if not history:
        return "❌ لا توجد بيانات كافية."
    return format_pair_square(history)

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
    return (f"<b>بوت الروليت — {BOT_VERSION}</b>\n\n• بس المربع 3 - أزواج: A -> B\n  لازم بينهم رقم على الأقل، وحد أقصى 4 أرقام\n  المباشر مرفوض، ما ينحسب زوج\n  لازم الزوج يتكرر مرتين+\n  مثال: 33 -> 25\n  صح: 33 , 10 , 25 (بينهم رقم)\n  صح: 33 , 10 , 12 , 8 , 5 , 25 (بينهم 4)\n  غلط: 33 , 25 (مباشر)\n\n<b>الألوان 🎨:</b>\n🔴 أحمر - ⚫ أسود - 🟢 صفر\n<b>الحجم 📏:</b>\nصغير 1-18 - كبير 19-36\n\n<b>العلامة الخضرا 🟢:</b>\nاذا طلعت علامة خضرا، ارسل الرقم مع x\nمثال: 28x\n\n<b>الاستخدام:</b>\n1) أرسل السجل كاملاً\n2) بعدها كل لفة كرقم واحد\n3) /status = القايمة الكاملة\n\n/start /status /help")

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
    # ===== المربع 3 فقط: هل الزوج كمل؟ =====
    # pending_avoid يخزن الأزواج اللي ناطرينها: [[first, second, gaps], ...]
    # gaps = عدد الأرقام اللي طاحت بينهم للحين
    # gaps = 0 يعني للحين ما طاح أي رقم بينهم، يعني طاح A للتو، وناطرين أول فاصل
    # إذا طاح B و gaps = 0، هذا مباشر، مرفوض، الزوج ينكسر
    # إذا طاح B و gaps = 1 أو 2 أو 3 أو 4، الزوج يكمل
    try:
        pending_pairs_raw = json.loads(user.get("pending_avoid") or "[]")
        if not isinstance(pending_pairs_raw, list): pending_pairs_raw = []
    except: pending_pairs_raw = []
    pending_pairs = []
    for p in pending_pairs_raw:
        if isinstance(p, list) and len(p) >= 2:
            gaps = p[2] if len(p) >= 3 and isinstance(p[2], int) else 0
            pending_pairs.append([p[0], p[1], gaps])
    pair_alert = ""
    pair_waiting_txt = ""
    old_history = list(history)
    pair_counts_old = get_pair_counts(old_history)
    completed = []
    still_waiting = []
    broken = []
    broken_direct = []
    for p in pending_pairs:
        first, second, gaps = p
        if number == second:
            if gaps == 0:
                # طاح B على طول بعد A، هذا مباشر، مرفوض
                broken_direct.append(p)
            else:
                # طاح B بعد فاصل 1 أو 2 أو 3 أو 4، الزوج يكمل
                completed.append(p)
            continue
        # رقم غير B، يعتبر فاصل
        new_gaps = gaps + 1
        if new_gaps > PAIR_MAX_GAP:
            # صار بينهم 5 أرقام، الزوج ينكسر
            broken.append(p)
        else:
            still_waiting.append([first, second, new_gaps])
    if completed:
        for first, second, gaps in completed:
            cnt = pair_counts_old.get((first, second), 0)
            b_color = get_color(second)
            b_size = get_size(second)
            if gaps == 1: gap_txt = "بينهم رقم واحد"
            elif gaps == 2: gap_txt = "بينهم رقمين"
            elif gaps == 3: gap_txt = "بينهم 3 أرقام"
            else: gap_txt = "بينهم 4 أرقام"
            pair_alert += f"\n\n🔗 <b>تنبيه المربع 3 - الزوج كمل!</b>\nالزوج <b>{first} -> {second}</b> كمل ({gap_txt})، تكرر <b>{cnt} مرات</b> قبل\n• يحب: {get_color_ar(b_color)} + {get_size_ar(b_size)}\n👉 العب على {get_color_ar(b_color)} + {get_size_ar(b_size)} بعد الزوج"
    if broken_direct:
        broken_txt = ", ".join([f"{p[0]} -> {p[1]}" for p in broken_direct])
        pair_alert += f"\n\n❌ الزوج انكسر - {broken_txt}، طاح {number} مباشر بعد {broken_direct[0][0]}، والمباشر مرفوض، لازم بينهم رقم على الأقل"
    if still_waiting and not completed and not broken_direct:
        waiting_for = ", ".join([str(p[1]) for p in still_waiting])
        pair_alert += f"\n\n⏳ <b>ناطر زوج - المربع 3:</b>\nطاح {number}، هذا فاصل، للحين ناطرين <b>{waiting_for}</b> يطيح، حد أقصى 4 أرقام بينهم، إذا ما طاح ينكسر"
    if broken:
        broken_txt = ", ".join([f"{p[0]} -> {p[1]}" for p in broken])
        pair_alert += f"\n\n❌ الزوج انكسر - {broken_txt}، طاح {number}، صار بينهم 5 أرقام"
    # ===== بعد ما سجلنا اللفة، هل الرقم هذا يبدأ زوج جديد ننطره؟ =====
    history.append(number)
    pair_square_new = get_pair_square(history)
    new_pending = []
    for a, b, cnt in pair_square_new:
        if a == number:
            new_pending.append([a, b, 0])
    # ندمج: still_waiting + new_pending، بدون تكرار
    merged = list(still_waiting)
    for np in new_pending:
        if [np[0], np[1]] not in [[m[0], m[1]] for m in merged]:
            merged.append(np)
    if new_pending:
        waiting_list = ", ".join([str(b) for _, b, _ in new_pending])
        pair_waiting_txt = f"\n\n⏳ <b>ناطر زوج - المربع 3:</b>\nطاح {number}، ناطرين <b>{waiting_list}</b> يطيح بعد رقم أو رقمين أو 3 أو 4 أرقام، المباشر ما ينحسب\nإذا طاح واحد منهم بعد فاصل، الزوج يكمل"
    save_user(chat_id, history=history, loss_streak=0, pending_avoid=merged)
    msg = f"{format_number_with_line(number)}\n✅ تم تسجيل {number}\n📚 المجموع: {len(history)}"
    msg += pair_alert + pair_waiting_txt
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
