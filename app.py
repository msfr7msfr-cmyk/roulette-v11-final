# -*- coding: utf-8 -*-
"""Roulette bot — V391 (250 Spins, Neighbor 5 numbers -> size/color 3 times, consecutive neighbor occurrences)."""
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

BOT_VERSION = "V391"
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

# ================= ترتيب الدولاب الأوروبي =================
# النيبر مو على الطاولة، النيبر على الدولاب
WHEEL = [0, 32, 15, 19, 4, 21, 2, 25, 17, 34, 6, 27, 13, 36, 11, 30, 8, 23, 10, 5, 24, 16, 33, 1, 20, 14, 31, 9, 22, 18, 29, 7, 28, 12, 35, 3, 26]
WHEEL_INDEX = {n: i for i, n in enumerate(WHEEL)}

def get_neighbor_group(center: int):
    # النيبر = 5 أرقام: الرقم + 2 يمين + 2 يسار على الدولاب
    # مثال 6: 17 - 34 - [6] - 27 - 13
    idx = WHEEL_INDEX[center]
    group = []
    for d in [-2, -1, 0, 1, 2]:
        group.append(WHEEL[(idx + d) % 37])
    return group
def get_neighbor_group_txt(center: int) -> str:
    g = get_neighbor_group(center)
    return " - ".join([str(x) for x in g])
def get_centers_for_number(n: int):
    # أي رقم يدخل في نيبر 5 مراكز
    # مثال 34 يدخل في نيبر: 25, 17, 34, 6, 27
    idx = WHEEL_INDEX[n]
    centers = []
    for d in [-2, -1, 0, 1, 2]:
        centers.append(WHEEL[(idx - d) % 37])
    return sorted(centers)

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

# ================= الفكرة الجديدة - النيبر =================
# النيبر = 5 أرقام: الرقم + 2 يمين + 2 يسار على الدولاب
# نحسب بس مرات النيبر، ورا بعض. الأرقام الطبيعية بينهم ما تنحسب وما تكسر
# مثال نيبر 6:
#   6 -> أحمر (1)
#   ... أرقام طبيعية مشت عادي ...
#   13 -> أحمر (2)
#   ... أرقام طبيعية ...
#   27 -> أحمر (3) = يعرض نيبر 6 -> أحمر
# إذا جا بعد واحد من النيبر نوع مختلف، ينمسح ويرجع من صفر
# مثال: 6 -> أحمر (1)، 13 -> أحمر (2)، 27 -> أسود ❌ انقطع! ينمسح
# الحجم لحاله، واللون لحاله. 0 يكسر الاثنين
# الثلاثة أرقام عادي يكونون نفس الرقم أو مختلفين، أهم شي من نفس النيبر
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

def get_streaks_for_neighbor(history: list[int], center: int):
    recent = history[-WINDOW:] if len(history) >= WINDOW else history[:]
    group = set(get_neighbor_group(center))
    pairs = []  # (A, B) A من النيبر، B اللي بعده مباشرة
    for i in range(len(recent) - 1):
        if recent[i] in group:
            pairs.append((recent[i], recent[i+1]))
    # سلسلة الحجم الحالية - ورا بعض على مرات النيبر فقط
    size_type = None
    size_list = []
    for a, b in pairs:
        t = get_size_type(b)
        if t is None:
            size_type = None
            size_list = []
            continue
        if t == size_type:
            size_list.append((a, b))
        else:
            size_type = t
            size_list = [(a, b)]
    # سلسلة اللون الحالية - ورا بعض على مرات النيبر فقط
    color_type = None
    color_list = []
    for a, b in pairs:
        t = get_color_type(b)
        if t is None:
            color_type = None
            color_list = []
            continue
        if t == color_type:
            color_list.append((a, b))
        else:
            color_type = t
            color_list = [(a, b)]
    return {
        "size_type": size_type, "size_list": size_list, "size_count": len(size_list),
        "color_type": color_type, "color_list": color_list, "color_count": len(color_list),
        "pairs": pairs,
    }

def get_pattern(history: list[int]):
    out = {}
    waiting = {}
    for center in range(37):
        st = get_streaks_for_neighbor(history, center)
        entry = {}
        wait_entry = {}
        if st["size_count"] >= 3:
            entry["size"] = (st["size_type"], st["size_list"])
        elif st["size_count"] == 2:
            wait_entry["size"] = (st["size_type"], st["size_list"])
        if st["color_count"] >= 3:
            entry["color"] = (st["color_type"], st["color_list"])
        elif st["color_count"] == 2:
            wait_entry["color"] = (st["color_type"], st["color_list"])
        if entry:
            out[center] = entry
        if wait_entry:
            waiting[center] = wait_entry
    return out, waiting

def format_pattern(history: list[int]) -> str:
    pattern, waiting = get_pattern(history)
    lines = [
        f"🎯 <b>الفكرة - النيبر (5 أرقام) -> كبير / صغير / أحمر / أسود، 3 مرات ورا بعض خلال 250 لفة:</b>",
        "النيبر = الرقم + 2 يمين + 2 يسار على الدولاب. مثال نيبر 6 = 17 - 34 - 6 - 27 - 13",
        "القاعدة: 3 أرقام من نفس النيبر، ورا بعض على مرات النيبر، كل واحد اللي بعده نفس النوع. الأرقام الطبيعية بينهم ما تكسر.",
        "إذا جا بعد واحد من النيبر نوع مختلف، ينمسح ويرجع من صفر. الحجم لحاله، واللون لحاله. 0 يكسر الاثنين",
        "⚠️ إذا النيبر كمل 3 مرات، لا تلعب الحين. انتظر لما أي رقم من النيبر يرجع ويطيح، بعدين العب على النوع بعده."
    ]
    if not pattern:
        lines.append("\n❌ فاضي - مافي نيبر وصل 3 مرات ورا بعض للحين")
    else:
        def max_count(item):
            vals = []
            for v in item[1].values():
                vals.append(len(v[1]))
            return max(vals) if vals else 0
        sorted_c = sorted(pattern.items(), key=max_count, reverse=True)
        lines.append("\n✅ <b>نيبرات كملت 3 مرات:</b>")
        for center, entry in sorted_c:
            lines.append(f"\n{format_number_with_line(center)}\n• <b>نيبر {center}</b> ({get_neighbor_group_txt(center)}):")
            if "size" in entry:
                t, lst = entry["size"]
                bs_txt = " , ".join([f"{a} -> {b}" for a, b in lst])
                lines.append(f"  ✅ <b>نيبر {center} -> {size_name(t)}</b> ورا بعض <b>{len(lst)} مرات</b> بدون انقطاع: {bs_txt}")
                lines.append(f"  👉 إذا طاح أي رقم من نيبر {center}، العب على: {size_name(t)} بعده")
            if "color" in entry:
                t, lst = entry["color"]
                bs_txt = " , ".join([f"{a} -> {b}" for a, b in lst])
                lines.append(f"  ✅ <b>نيبر {center} -> {color_name(t)}</b> ورا بعض <b>{len(lst)} مرات</b> بدون انقطاع: {bs_txt}")
                lines.append(f"  👉 إذا طاح أي رقم من نيبر {center}، العب على: {color_name(t)} بعده")
    if waiting:
        lines.append("\n⏳ <b>ننطر - وصلوا 2 مرات، باقي مرة وحدة ويكملون 3:</b>")
        for center, entry in sorted(waiting.items()):
            lines.append(f"• <b>نيبر {center}</b> ({get_neighbor_group_txt(center)}):")
            if "size" in entry:
                t, lst = entry["size"]
                bs_txt = " , ".join([f"{a} -> {b}" for a, b in lst])
                lines.append(f"  ⏳ <b>نيبر {center} -> {size_name(t)}</b> صاير <b>2 مرات</b>: {bs_txt} - ننطر مرة ثالثة من نفس النيبر يروح {size_name(t)}")
            if "color" in entry:
                t, lst = entry["color"]
                bs_txt = " , ".join([f"{a} -> {b}" for a, b in lst])
                lines.append(f"  ⏳ <b>نيبر {center} -> {color_name(t)}</b> صاير <b>2 مرات</b>: {bs_txt} - ننطر مرة ثالثة من نفس النيبر يروح {color_name(t)}")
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
    return (f"<b>بوت الروليت — {BOT_VERSION}</b>\n\n• الفكرة:\n  النيبر = 5 أرقام: الرقم + 2 يمين + 2 يسار على الدولاب\n  مثال نيبر 6 = 17 - 34 - 6 - 27 - 13\n  3 أرقام من نفس النيبر، ورا بعض على مرات النيبر، كل واحد اللي بعده نفس النوع\n  الأرقام الطبيعية بينهم ما تكسر\n  الحجم: كبير 19-36 / صغير 1-18\n  اللون: أحمر 🔴 / أسود ⚫\n  مثال: 6 -> أحمر (1)، 13 -> أحمر (2)، 27 -> أحمر (3) = نيبر 6 -> أحمر\n\n• التنبيه الصح:\n  لما أي رقم من النيبر يطيح، يجيك تنبيه: العب على النوع بعده\n  لأن اللي بعده للحين ما طاح\n\n<b>الألوان 🎨:</b>\n🔴 أحمر - ⚫ أسود - 🟢 صفر\n<b>الحجم 📏:</b>\nصغير 1-18 - كبير 19-36\n\n<b>العلامة الخضرا 🟢:</b>\nاذا طلعت علامة خضرا، ارسل الرقم مع x\nمثال: 28x\n\n<b>الاستخدام:</b>\n1) أرسل السجل كاملاً\n2) بعدها كل لفة كرقم واحد\n3) /status = القايمة الكاملة\n\n/start /status /help")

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

    # ===== 1. التنبيه الأساسي: رقم من النيبر طاح الحين =====
    # نحسب السلسلة من السجل القديم، قبل ما نضيف الرقم الجديد
    # لأن الرقم الجديد هو من النيبر، واللي بعده للحين ما طاح
    centers = get_centers_for_number(number)
    playable = []  # (center, kind, type, list) - كمل 3 من قبل
    waiting_now = []  # (center, kind, type, list) - صاير 2 من قبل، هذا الثالث
    for center in centers:
        st = get_streaks_for_neighbor(history, center)
        if st["size_count"] >= 3:
            playable.append((center, "size", st["size_type"], st["size_list"]))
        elif st["size_count"] == 2:
            waiting_now.append((center, "size", st["size_type"], st["size_list"]))
        if st["color_count"] >= 3:
            playable.append((center, "color", st["color_type"], st["color_list"]))
        elif st["color_count"] == 2:
            waiting_now.append((center, "color", st["color_type"], st["color_list"]))

    # ===== 2. هل الزوج اللي قبله كمل المرة الثالثة بالضبط؟ معلومة فقط =====
    prev_num = history[-1] if history else None
    history.append(number)
    save_user(chat_id, history=history, loss_streak=0, pending_avoid=[])
    completed_info = ""
    if prev_num is not None:
        prev_centers = get_centers_for_number(prev_num)
        just_completed = []
        for center in prev_centers:
            st_after = get_streaks_for_neighbor(history, center)
            if st_after["size_count"] == 3:
                just_completed.append((center, "size", st_after["size_type"], st_after["size_list"]))
            if st_after["color_count"] == 3:
                just_completed.append((center, "color", st_after["color_type"], st_after["color_list"]))
        if just_completed:
            parts = []
            for center, kind, t, lst in just_completed:
                bs_txt = " , ".join([f"{a} -> {b}" for a, b in lst])
                name = size_name(t) if kind == "size" else color_name(t)
                parts.append(f"• <b>نيبر {center} ({get_neighbor_group_txt(center)}) -> {name}</b> كمل <b>3 مرات ورا بعض</b> بدون انقطاع: {bs_txt}\n  ⏳ لا تلعب الحين، لأن {number} طاح خلاص. انتظر لما أي رقم من نيبر {center} يرجع ويطيح، بعدين العب على {name} بعده")
            completed_info = f"\n\nℹ️ <b>الفكرة كملت 3 مرات ورا بعض (معلومة فقط):</b>\n" + "\n".join(parts)

    msg = f"{format_number_with_line(number)}\n✅ تم تسجيل {number}\n📚 المجموع: {len(history)}"

    if playable:
        parts = []
        for center, kind, t, lst in playable:
            bs_txt = " , ".join([f"{a} -> {b}" for a, b in lst])
            name = size_name(t) if kind == "size" else color_name(t)
            parts.append(f"• <b>نيبر {center} ({get_neighbor_group_txt(center)}) -> {name}</b> صاير <b>{len(lst)} مرات ورا بعض</b> من قبل بدون انقطاع: {bs_txt}\n  👉 العب على: {name} بعده")
        msg += f"\n\n🎯🎯🎯🎯🎯🎯🎯🎯\n<b>🎯 تنبيه! {number} طاح الحين - هو من نيبر - العب بعده!</b>\n🎯🎯🎯🎯🎯🎯🎯🎯\n{format_number_with_line(number)}\n" + "\n".join(parts) + f"\n\n⚡ <b>العب الحين على اللفة الجاية، لأن اللي بعد {number} للحين ما طاح</b>"

    if waiting_now:
        parts = []
        for center, kind, t, lst in waiting_now:
            bs_txt = " , ".join([f"{a} -> {b}" for a, b in lst])
            name = size_name(t) if kind == "size" else color_name(t)
            parts.append(f"• <b>نيبر {center} ({get_neighbor_group_txt(center)}) -> {name}</b> صاير <b>2 مرات</b>: {bs_txt}\n  ⏳ <b>{number} هو الثالث من نفس النيبر - ننطر اللي بعده، إذا راح {name} يكمل 3 ويعرضه</b>")
        msg += f"\n\n⏳ <b>ننطر - هذا الثالث من النيبر:</b>\n" + "\n".join(parts)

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
