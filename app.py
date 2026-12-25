# -*- coding: utf-8 -*-
"""Roulette bot — V379 (250 Spins, COLOR + SIZE + PAIR gap 0 or 1 + Green Alert)."""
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

BOT_VERSION = "V379"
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

# ================= المربع 1 - الألوان =================
COLOR_MIN = 3
def get_color_streaks(history: list[int]):
    recent = history[-WINDOW:] if len(history) >= WINDOW else history[:]
    streak = {}
    for i in range(len(recent) - 1):
        prev = recent[i]
        cur = get_color(recent[i + 1])
        if cur == 'ZERO':
            streak[prev] = ['ZERO', 0]
            continue
        last, count = streak.get(prev, [None, 0])
        count = count + 1 if cur == last else 1
        streak[prev] = [cur, count]
    return streak
def get_color_square(history: list[int]):
    streak = get_color_streaks(history)
    out = []
    for num in sorted(streak.keys()):
        col, cnt = streak[num]
        if cnt >= COLOR_MIN and col in ['RED', 'BLACK']:
            out.append((num, col, cnt))
    return out
def format_color_square(history: list[int]) -> str:
    square = get_color_square(history)
    recent = history[-WINDOW:] if len(history) >= WINDOW else history[:]
    red_c = sum(1 for n in recent if n in RED_NUMBERS)
    black_c = sum(1 for n in recent if n in BLACK_NUMBERS)
    zero_c = sum(1 for n in recent if n == 0)
    lines = [
        f"🎨 <b>توزيع الألوان (آخر {WINDOW}):</b> 🔴 {red_c} - ⚫ {black_c} - 🟢 {zero_c}",
        "",
        f"🟥⬛ <b>المربع 1 - الألوان - 3+ مرات ورا بعض:</b>"
    ]
    if not square:
        lines.append("❌ فاضي")
    else:
        for num, col, cnt in square:
            lines.append(f"{format_number_with_line(num)}\n• راح {get_color_ar(col)}: <b>{cnt} مرات ورا بعض</b>")
    return "\n".join(lines)

# ================= المربع 2 - صغير / كبير =================
SIZE_MIN = 3
def get_size_streaks(history: list[int]):
    recent = history[-WINDOW:] if len(history) >= WINDOW else history[:]
    streak = {}
    for i in range(len(recent) - 1):
        prev = recent[i]
        cur = get_size(recent[i + 1])
        if cur == 'zero':
            streak[prev] = ['zero', 0]
            continue
        last, count = streak.get(prev, [None, 0])
        count = count + 1 if cur == last else 1
        streak[prev] = [cur, count]
    return streak
def get_size_square(history: list[int]):
    streak = get_size_streaks(history)
    out = []
    for num in sorted(streak.keys()):
        sz, cnt = streak[num]
        if cnt >= SIZE_MIN and sz in ['small', 'big']:
            out.append((num, sz, cnt))
    return out
def format_size_square(history: list[int]) -> str:
    square = get_size_square(history)
    recent = history[-WINDOW:] if len(history) >= WINDOW else history[:]
    small_c = sum(1 for n in recent if 1 <= n <= 18)
    big_c = sum(1 for n in recent if 19 <= n <= 36)
    lines = [
        "",
        f"📏 <b>توزيع الحجم (آخر {WINDOW}):</b> صغير 1-18: {small_c} - كبير 19-36: {big_c}",
        "",
        f"🆕 <b>المربع 2 - صغير / كبير - 3+ مرات ورا بعض:</b>"
    ]
    if not square:
        lines.append("❌ فاضي")
    else:
        for num, sz, cnt in square:
            lines.append(f"{format_number_with_line(num)}\n• راح {get_size_ar(sz)}: <b>{cnt} مرات ورا بعض</b>")
    return "\n".join(lines)

# ================= المربع 3 - أزواج: ورا بعض أو بينهم رقم واحد =================
# الزوج = A -> B
# الشكل 1: A , B (ورا بعض على طول، صفر فاصل)
# الشكل 2: A , X , B (بينهم رقم واحد X)
# إذا بينهم رقمين أو أكثر، مو زوج
# لازم الزوج يتكرر مرتين عشان يدخل المربع
PAIR_MIN = 2
def get_pair_counts(history: list[int]):
    recent = history[-WINDOW:] if len(history) >= WINDOW else history[:]
    counts = {}
    for i in range(len(recent)):
        a = recent[i]
        # نشوف اللفتين اللي بعد A: اللي بعدها على طول، واللي بعدها برقم واحد
        next_bs = set()
        if i + 1 < len(recent):
            next_bs.add(recent[i + 1])
        if i + 2 < len(recent):
            next_bs.add(recent[i + 2])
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
        "",
        f"🔗 <b>المربع 3 - أزواج - ورا بعض أو بينهم رقم واحد - تكررت مرتين+:</b>",
        "الزوج = A -> B : يا B يطيح ورا A على طول، يا بينهم رقم واحد بس"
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
    return format_color_square(history) + "\n" + format_size_square(history) + "\n" + format_pair_square(history)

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
    return (f"<b>بوت الروليت — {BOT_VERSION}</b>\n\n• المربع 1 - الألوان: رقم راح لنفس اللون 3+ مرات ورا بعض\n• المربع 2 - الحجم: رقم راح لنفس الحجم (صغير/كبير) 3+ مرات ورا بعض\n• المربع 3 - أزواج: A -> B، يا B ورا A على طول، يا بينهم رقم واحد بس، تكرر مرتين+\n  مثال: 33 -> 25 يعني 33 طاح، و25 طاح بعده على طول أو بعد رقم واحد\n\n<b>الألوان 🎨:</b>\n🔴 أحمر - ⚫ أسود - 🟢 صفر\n<b>الحجم 📏:</b>\nصغير 1-18 - كبير 19-36\n\n<b>العلامة الخضرا 🟢:</b>\nاذا طلعت علامة خضرا، ارسل الرقم مع x\nمثال: 28x\n\n<b>الاستخدام:</b>\n1) أرسل السجل كاملاً\n2) بعدها كل لفة كرقم واحد\n3) /status = القايمة الكاملة\n\n/start /status /help")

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
    # ===== المربع 3: هل الزوج كمل؟ =====
    # pending_avoid يخزن الأزواج اللي ناطرينها: [[first, second, misses], ...]
    # misses = 0 يعني للحين ما طاح فاصل، misses = 1 يعني طاح فاصل واحد، للحين ننطر
    try:
        pending_pairs_raw = json.loads(user.get("pending_avoid") or "[]")
        if not isinstance(pending_pairs_raw, list): pending_pairs_raw = []
    except: pending_pairs_raw = []
    pending_pairs = []
    for p in pending_pairs_raw:
        if isinstance(p, list) and len(p) >= 2:
            misses = p[2] if len(p) >= 3 and isinstance(p[2], int) else 0
            pending_pairs.append([p[0], p[1], misses])
    pair_alert = ""
    pair_waiting_txt = ""
    old_history = list(history)
    pair_counts_old = get_pair_counts(old_history)
    # 1 - هل الرقم اللي طاح الحين يكمل زوج كنا ناطرينه؟
    completed = [p for p in pending_pairs if p[1] == number]
    still_waiting = []
    broken = []
    for p in pending_pairs:
        if p[1] == number:
            continue
        if p[2] == 0:
            # أول رقم غير المطلوب، نعتبره فاصل واحد، نعطيه فرصة ثانية
            still_waiting.append([p[0], p[1], 1])
        else:
            # هذا ثاني رقم غير المطلوب، يعني صار بينهم رقمين، الزوج ينكسر
            broken.append(p)
    if completed:
        for first, second, misses in completed:
            cnt = pair_counts_old.get((first, second), 0)
            b_color = get_color(second)
            b_size = get_size(second)
            gap_txt = "ورا بعض على طول، صفر فاصل" if misses == 0 else "بينهم رقم واحد"
            pair_alert += f"\n\n🔗 <b>تنبيه المربع 3 - الزوج كمل!</b>\nالزوج <b>{first} -> {second}</b> كمل ({gap_txt})، تكرر <b>{cnt} مرات</b> قبل\n• يحب: {get_color_ar(b_color)} + {get_size_ar(b_size)}\n👉 العب على {get_color_ar(b_color)} + {get_size_ar(b_size)} بعد الزوج"
    if still_waiting and not completed:
        # ناطرين للحين، طاح فاصل واحد بس، ما نكسر
        waiting_for = ", ".join([str(p[1]) for p in still_waiting])
        pair_alert += f"\n\n⏳ <b>ناطر زوج - المربع 3:</b>\nطاح {number}، هذا فاصل واحد بس، للحين ناطرين <b>{waiting_for}</b> يطيح في اللفة الجاية، إذا ما طاح ينكسر"
    if broken:
        broken_txt = ", ".join([f"{p[0]} -> {p[1]}" for p in broken])
        pair_alert += f"\n\n❌ الزوج انكسر - {broken_txt}، طاح {number}، صار بينهم رقمين"
    # ===== المربع 1 + 2 =====
    color_streak = get_color_streaks(old_history)
    size_streak = get_size_streaks(old_history)
    alert12 = ""
    if number in color_streak:
        col, cnt = color_streak[number]
        if cnt >= COLOR_MIN and col in ['RED', 'BLACK']:
            alert12 += f"\n\n🎨 <b>تنبيه المربع 1 - ألوان!</b>\nالرقم {number} راح {get_color_ar(col)} <b>{cnt} مرات ورا بعض</b>\n👉 العب على {get_color_ar(col)} بعد {number}"
    if number in size_streak:
        sz, cnt = size_streak[number]
        if cnt >= SIZE_MIN and sz in ['small', 'big']:
            alert12 += f"\n\n📏 <b>تنبيه المربع 2 - صغير / كبير!</b>\nالرقم {number} راح {get_size_ar(sz)} <b>{cnt} مرات ورا بعض</b>\n👉 العب على {get_size_ar(sz)} بعد {number}"
    # ===== بعد ما سجلنا اللفة، هل الرقم هذا يبدأ زوج جديد ننطره؟ =====
    history.append(number)
    pair_square_new = get_pair_square(history)
    new_pending = []
    # الأزواج اللي تبدأ بهذا الرقم
    for a, b, cnt in pair_square_new:
        if a == number:
            new_pending.append([a, b, 0])
    # نضيف الأزواج اللي للحين ناطرينها (اللي طاح فاصل واحد بس) - ما نضيعها
    # بس إذا الرقم الجديد نفسه هو بداية زوج جديد، نضيفه بعد
    # ملاحظة: إذا الزوج كمل، ما نرجع ننطره من جديد بنفس اللفة، ننطر اللفة الجاية
    # ندمج: still_waiting + new_pending، بدون تكرار
    merged = list(still_waiting)
    for np in new_pending:
        if [np[0], np[1]] not in [[m[0], m[1]] for m in merged]:
            merged.append(np)
    if merged and not completed:
        # إذا ما كمل زوج الحين، نعرض اللي ناطرينه
        pass
    if new_pending:
        waiting_list = ", ".join([str(b) for _, b, _ in new_pending])
        pair_waiting_txt = f"\n\n⏳ <b>ناطر زوج - المربع 3:</b>\nطاح {number}، ناطرين <b>{waiting_list}</b> يطيح وراه على طول أو بعد رقم واحد بس\nإذا طاح واحد منهم، الزوج يكمل"
    save_user(chat_id, history=history, loss_streak=0, pending_avoid=merged)
    msg = f"{format_number_with_line(number)}\n✅ تم تسجيل {number}\n📚 المجموع: {len(history)}"
    msg += alert12 + pair_alert + pair_waiting_txt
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
