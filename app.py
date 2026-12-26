# -*- coding: utf-8 -*-
"""Roulette bot — V389 (250 Spins, A -> 4 in a row streak, break resets)."""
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

BOT_VERSION = "V389"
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
def is_big(n: int) -> bool:
    return 19 <= n <= 36
def is_small(n: int) -> bool:
    return 1 <= n <= 18

# ================= الفكرة - ورا بعض بدون انقطاع =================
# لازم 4 مرات ورا بعض، بدون أي شي مختلف بينهم
# إذا جا شي مختلف بالنص، ينمسح ويرجع من صفر
# ✅ 32 -> 30 كبير (1)
# ✅ 32 -> 25 كبير (2)
# ✅ 32 -> 36 كبير (3)
# ✅ 32 -> 22 كبير (4) = 32 -> كبير 4 ورا بعض
# ❌ 32 -> 30 كبير (1)
# ❌ 32 -> 25 كبير (2)
# ❌ 32 -> 5 صغير <- انقطع! ينمسح
# ❌ 32 -> 36 كبير (1 من جديد)
# ❌ 32 -> 22 كبير (2 من جديد) = بس 2، ما يعرضه
# نفس الشي اللون:
# ✅ 32 -> 1 أحمر، 32 -> 7 أحمر، 32 -> 19 أحمر، 32 -> 30 أحمر = 4 أحمر ورا بعض
# ❌ 32 -> 1 أحمر، 32 -> 7 أحمر، 32 -> 2 أسود <- انقطع! ينمسح، يرجع من 1
# الحجم لحاله، واللون لحاله:
# 32 -> كبير أحمر، 32 -> كبير أسود = الحجم ما انقطع (كلهم كبار) ✅
# لكن اللون انقطع (أحمر ثم أسود) ❌
# 0 يكسر الاثنين، لأنه لا كبير ولا صغير، ولا أحمر ولا أسود
def get_size_type(n: int):
    if n == 0: return None
    return "big" if is_big(n) else "small"
def get_color_type(n: int):
    if n in RED_NUMBERS: return "red"
    if n in BLACK_NUMBERS: return "black"
    return None
def size_name(t: str) -> str:
    if t == "big": return "كبير 19-36"
    if t == "small": return "صغير 1-18"
    return t
def color_name(t: str) -> str:
    if t == "red": return "🔴 أحمر"
    if t == "black": return "⚫ أسود"
    return t

def get_streaks_for_a(history: list[int], a_target: int):
    # يرجع السلسلة الحالية فقط، آخر سلسلة بدون انقطاع
    # مثال: 32 -> كبير، كبير، صغير، كبير، كبير
    # السلسلة الحالية للحجم = 2 كبار فقط، لأن الصغير كسر اللي قبله
    recent = history[-WINDOW:] if len(history) >= WINDOW else history[:]
    # نجمع كل الـ B اللي بعد A بالترتيب
    bs = []
    for i in range(len(recent) - 1):
        if recent[i] == a_target:
            bs.append(recent[i+1])
    # سلسلة الحجم الحالية
    size_type = None
    size_list = []
    for b in bs:
        t = get_size_type(b)
        if t is None:
            # 0 يكسر
            size_type = None
            size_list = []
            continue
        if t == size_type:
            size_list.append(b)
        else:
            size_type = t
            size_list = [b]
    # سلسلة اللون الحالية
    color_type = None
    color_list = []
    for b in bs:
        t = get_color_type(b)
        if t is None:
            color_type = None
            color_list = []
            continue
        if t == color_type:
            color_list.append(b)
        else:
            color_type = t
            color_list = [b]
    return {
        "size_type": size_type, "size_list": size_list, "size_count": len(size_list),
        "color_type": color_type, "color_list": color_list, "color_count": len(color_list),
        "all_bs": bs,
    }

def get_pattern(history: list[int]):
    # بس اللي سلسلته الحالية وصلت 4 أو أكثر
    recent = history[-WINDOW:] if len(history) >= WINDOW else history[:]
    all_a = set()
    for i in range(len(recent) - 1):
        all_a.add(recent[i])
    out = {}
    for a in sorted(all_a):
        st = get_streaks_for_a(history, a)
        entry = {}
        if st["size_count"] >= 4:
            entry["size"] = (st["size_type"], st["size_list"])
        if st["color_count"] >= 4:
            entry["color"] = (st["color_type"], st["color_list"])
        if entry:
            out[a] = entry
    return out

def format_pattern(history: list[int]) -> str:
    pattern = get_pattern(history)
    lines = [
        f"🎯 <b>الفكرة - رقم يرجع ومعاه نفس الشي 4 مرات ورا بعض خلال 250 لفة:</b>",
        "القاعدة: A -> B مباشرة، و B يكون نفس الشي 4 مرات ورا بعض بدون انقطاع. إذا جا شي مختلف بالنص، ينمسح ويرجع من صفر.",
        "الحجم لحاله: كبير / صغير - اللون لحاله: أحمر / أسود - 0 يكسر الاثنين",
        "⚠️ إذا A كمل 4 مرات ورا بعض، لا تلعب الحين. انتظر لما A نفسه يرجع ويطيح، بعدين العب على النوع بعده."
    ]
    if not pattern:
        lines.append("❌ فاضي - مافي رقم وصل 4 مرات ورا بعض بدون انقطاع للحين")
    else:
        def max_count(item):
            vals = []
            for v in item[1].values():
                vals.append(len(v[1]))
            return max(vals) if vals else 0
        sorted_a = sorted(pattern.items(), key=max_count, reverse=True)
        for a, entry in sorted_a:
            lines.append(f"{format_number_with_line(a)}\n• الرقم <b>{a}</b>:")
            if "size" in entry:
                t, lst = entry["size"]
                bs_txt = " , ".join([f"{a} -> {b}" for b in lst])
                lines.append(f"  ✅ <b>{a} -> {size_name(t)}</b> ورا بعض <b>{len(lst)} مرات</b> بدون انقطاع: {bs_txt}")
                lines.append(f"  👉 إذا رجع {a} وطاح، العب على: {size_name(t)} بعده")
            if "color" in entry:
                t, lst = entry["color"]
                bs_txt = " , ".join([f"{a} -> {b}" for b in lst])
                lines.append(f"  ✅ <b>{a} -> {color_name(t)}</b> ورا بعض <b>{len(lst)} مرات</b> بدون انقطاع: {bs_txt}")
                lines.append(f"  👉 إذا رجع {a} وطاح، العب على: {color_name(t)} بعده")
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
    return (f"<b>بوت الروليت — {BOT_VERSION}</b>\n\n• الفكرة:\n  رقم A يطيح، وبعده مباشرة B\n  B يكون نفس الشي 4 مرات ورا بعض بدون انقطاع\n  إذا جا شي مختلف بالنص، ينمسح ويرجع من صفر\n  الحجم: كبير 19-36 / صغير 1-18\n  اللون: أحمر 🔴 / أسود ⚫\n  مثال: 32 -> كبير 4 ورا بعض\n\n• التنبيه الصح:\n  لما A نفسه يطيح، يجيك تنبيه: العب على النوع بعده\n  لأن اللي بعده للحين ما طاح\n\n<b>الألوان 🎨:</b>\n🔴 أحمر - ⚫ أسود - 🟢 صفر\n<b>الحجم 📏:</b>\nصغير 1-18 - كبير 19-36\n\n<b>العلامة الخضرا 🟢:</b>\nاذا طلعت علامة خضرا، ارسل الرقم مع x\nمثال: 28x\n\n<b>الاستخدام:</b>\n1) أرسل السجل كاملاً\n2) بعدها كل لفة كرقم واحد\n3) /status = القايمة الكاملة\n\n/start /status /help")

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

    # ===== 1. التنبيه الأساسي: الرقم نفسه طاح الحين =====
    # نحسب السلسلة من السجل القديم، قبل ما نضيف الرقم الجديد
    # لأن الرقم الجديد هو A، واللي بعده للحين ما طاح
    st_before = get_streaks_for_a(history, number)
    playable = []
    if st_before["size_count"] >= 4:
        playable.append(("size", st_before["size_type"], st_before["size_list"]))
    if st_before["color_count"] >= 4:
        playable.append(("color", st_before["color_type"], st_before["color_list"]))

    # ===== 2. هل الزوج اللي قبله كمل المرة الرابعة بالضبط؟ معلومة فقط =====
    prev_num = history[-1] if history else None
    history.append(number)
    save_user(chat_id, history=history, loss_streak=0, pending_avoid=[])
    completed_info = ""
    if prev_num is not None:
        st_after = get_streaks_for_a(history, prev_num)
        just_completed = []
        # كمل بالضبط 4، مو 5 أو 6، عشان ما يكرر التنبيه كل لفة
        if st_after["size_count"] == 4:
            just_completed.append(("size", st_after["size_type"], st_after["size_list"]))
        if st_after["color_count"] == 4:
            just_completed.append(("color", st_after["color_type"], st_after["color_list"]))
        if just_completed:
            parts = []
            for kind, t, lst in just_completed:
                bs_txt = " , ".join([f"{prev_num} -> {b}" for b in lst])
                if kind == "size":
                    name = size_name(t)
                else:
                    name = color_name(t)
                parts.append(f"• <b>{prev_num} -> {name}</b> كمل <b>4 مرات ورا بعض</b> بدون انقطاع: {bs_txt}\n  ⏳ لا تلعب الحين، لأن {number} طاح خلاص. انتظر لما {prev_num} يرجع ويطيح، بعدين العب على {name} بعده")
            completed_info = f"\n\nℹ️ <b>الفكرة كملت 4 مرات ورا بعض (معلومة فقط):</b>\n" + "\n".join(parts)

    msg = f"{format_number_with_line(number)}\n✅ تم تسجيل {number}\n📚 المجموع: {len(history)}"

    if playable:
        parts = []
        for kind, t, lst in playable:
            bs_txt = " , ".join([f"{number} -> {b}" for b in lst])
            if kind == "size":
                name = size_name(t)
            else:
                name = color_name(t)
            parts.append(f"• <b>{number} -> {name}</b> صاير <b>{len(lst)} مرات ورا بعض</b> من قبل بدون انقطاع: {bs_txt}\n  👉 العب على: {name} بعده")
        msg += f"\n\n🎯🎯🎯🎯🎯🎯🎯🎯\n<b>🎯 تنبيه! {number} طاح الحين - العب بعده!</b>\n🎯🎯🎯🎯🎯🎯🎯🎯\n{format_number_with_line(number)}\n" + "\n".join(parts) + f"\n\n⚡ <b>العب الحين على اللفة الجاية، لأن اللي بعد {number} للحين ما طاح</b>"

    msg += completed_info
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
