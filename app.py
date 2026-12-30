# -*- coding: utf-8 -*-
"""Roulette bot — V513 (راح على لون واحد بس مرتين + اللون الثاني 0 - خلال 125)."""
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

BOT_VERSION = "V513"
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
WINDOW = 125  # V513 - نحسب من آخر 125 لفة فقط
NEED = 2  # لازم مرتين على لون واحد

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

# ===== V513 =====
# لكل رقم نحسب: same = كم مرة بعده جا نفس لونه، opp = كم مرة بعده جا المعاكس
# معتمد اذا:
#  (same >= 2 و opp == 0) -> العب على لونه
#  او (opp >= 2 و same == 0) -> العب على المعاكس
# اذا same > 0 و opp > 0 -> راح على اللونين -> ينمسح فورا
# صفر ما يحسب

def get_dynamic(history: list[int]):
    recent = history[-WINDOW:] if len(history) > WINDOW else history
    freq = {}
    for n in recent: freq[n] = freq.get(n, 0) + 1

    stats = {}
    for n in range(1, 37):
        own = get_color(n)
        opp_color = "RED" if own == "BLACK" else "BLACK"
        same = 0; opp = 0; zero = 0; total = 0
        for i in range(len(recent) - 1):
            if recent[i] == n:
                total += 1
                nxt_c = get_color(recent[i + 1])
                if nxt_c == own:
                    same += 1
                elif nxt_c == opp_color:
                    opp += 1
                else:
                    zero += 1
        stats[n] = {"own": own, "same": same, "opp": opp, "zero": zero, "total": total}

    qualified = []
    waiting = []  # راح على لون واحد مرة وحدة بس + اللون الثاني 0 - قريب
    deleted = []  # راح على اللونين - انمسح
    for n in range(1, 37):
        s = stats[n]
        if s["same"] > 0 and s["opp"] > 0:
            deleted.append(n)
        elif (s["same"] >= NEED and s["opp"] == 0) or (s["opp"] >= NEED and s["same"] == 0):
            qualified.append(n)
        elif (s["same"] == 1 and s["opp"] == 0) or (s["opp"] == 1 and s["same"] == 0):
            waiting.append(n)

    triggers = {}
    for n in qualified:
        s = stats[n]
        # اذا راح على لونه، العب لونه، واذا راح على المعاكس، العب المعاكس
        if s["same"] >= NEED and s["opp"] == 0:
            bet = s["own"]
            kind = "على لونه"
        else:
            bet = "RED" if s["own"] == "BLACK" else "BLACK"
            kind = "على المعاكس"
        triggers[n] = {"type": "PURE_COLOR", "group": kind, "same": s["same"], "opp": s["opp"], "zero": s["zero"], "total": s["total"], "bet": bet, "bet_ar": get_color_ar(bet), "kind": kind}

    return {
        "recent": recent, "freq": freq, "trans": {},
        "stats": stats,
        "qualified": qualified, "waiting": waiting, "deleted": deleted,
        "groups": {"QUALIFIED": qualified, "WAITING": waiting, "DELETED": deleted},
        "triggers": triggers,
        "trigger_list": qualified,
        "top5": qualified,
        "loved_cols": [], "hated_col": None,
        "breaker": None, "clean": True,
        "black_strong": qualified, "red_strong": qualified,
    }

def analyze_all(history: list[int]) -> str:
    if not history: return "❌ لا توجد بيانات كافية."
    d = get_dynamic(history)
    lines = [
        f"🎯 <b>الفكرة - V513 - راح على لون واحد بس مرتين + الثاني 0 - خلال 125:</b>",
        f"📊 نحسب من آخر {len(d['recent'])} لفة فقط",
        f"📏 الشرط: مرتين على لون واحد، ولا مرة على اللون الثاني",
    ]
    if d["qualified"]:
        q_str = " - ".join([str(x) for x in d["qualified"]])
        lines.append(f"\n<b>✅ الأرقام المعتمدة ({len(d['qualified'])}): {q_str}</b>")
        for n in d["qualified"]:
            s = d["stats"][n]
            t = d["triggers"][n]
            lines.append(f"• <b>{n}</b> {get_color_ar(s['own'])} - طاح {s['total']} مرة، بعده أحمر {s['same'] if s['own']=='RED' else s['opp']}، أسود {s['same'] if s['own']=='BLACK' else s['opp']} 👉 العب {t['bet_ar']} ({t['kind']})")
    else:
        lines.append(f"\n<b>✅ الأرقام المعتمدة: ولا رقم</b>")

    if d["waiting"]:
        lines.append(f"\n<b>⏳ قريب (راح على لون واحد مرة وحدة + الثاني 0):</b>")
        for n in d["waiting"]:
            s = d["stats"][n]
            go_color = s["own"] if s["same"] == 1 else ("RED" if s["own"] == "BLACK" else "BLACK")
            lines.append(f"• <b>{n}</b> {get_color_ar(s['own'])} - راح {get_color_ar(go_color)} 1 مرة، الثاني 0 - ناقصه مرة")

    lines.append(f"\n<b>🗑️ انمسح (راح على اللونين): {len(d['deleted'])} رقم</b>")
    if d["deleted"]:
        lines.append(" - ".join([str(x) for x in d["deleted"]]))

    lines.append(f"\n<b>القاعدة:</b>")
    lines.append(f"✅ طاح رقم معتمد 👉 العب على <b>اللون اللي راح عليه مرتين</b>")
    lines.append(f"❌ طاح رقم راح على اللونين 👉 انمسح، لا تلعب")
    lines.append(f"🔄 إذا رقم معتمد راح على اللون الثاني، ينمسح فوراً")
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
    return (f"<b>بوت الروليت — {BOT_VERSION}</b>\n\n• الفكرة - راح على لون واحد بس مرتين + الثاني 0 - خلال 125:\n  🎯 أحمر راح أحمر مرتين + أسود 0 👉 العب أحمر\n  🎯 أحمر راح أسود مرتين + أحمر 0 👉 العب أسود\n  🎯 أسود راح أسود مرتين + أحمر 0 👉 العب أسود\n  🎯 أسود راح أحمر مرتين + أسود 0 👉 العب أحمر\n  🗑️ إذا راح على اللونين، ينمسح فوراً\n\n<b>الألوان 🎨:</b>\n🔴 أحمر - ⚫ أسود - 🟢 صفر\n\n<b>العلامة الخضرا 🟢:</b>\nاذا طلعت علامة خضرا، ارسل الرقم مع x\nمثال: 28x\n\n<b>الاستخدام:</b>\n1) أرسل السجل كاملاً (125 رقم)\n2) بعدها كل لفة كرقم واحد\n3) /status = المعتمدين + القريبين + المنمسحين\n\n/start /status /help")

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
        bet_ar = info["bet_ar"]
        msg += f"\n\n✅✅✅✅✅✅✅✅\n<b>✅ {number} معتمد - راح على لون واحد بس - العب {bet_ar}!</b>\n✅✅✅✅✅✅✅✅\n{format_number_with_line(number)}\n"
        msg += f"• <b>الرقم اللي طاح: {number} - {get_color_ar(get_color(number))}</b>\n"
        msg += f"• طاح {info['total']} مرة، بعده نفس اللون {info['same']}، معاكس {info['opp']}\n"
        msg += f"• 👉 <b>العب الحين على: {bet_ar} ({info['kind']})</b>\n"
        msg += f"\n⚡ <b>العب الحين على اللفة الجاية - {bet_ar}</b>"
    else:
        s = before["stats"].get(number, {"same": 0, "opp": 0})
        msg += f"\n\n❌❌❌❌❌❌❌❌\n<b>❌ {number} مو معتمد - لا تلعب</b>\n❌❌❌❌❌❌❌❌\n{format_number_with_line(number)}\n"
        if s["same"] > 0 and s["opp"] > 0:
            msg += f"• <b>الرقم اللي طاح: {number} - انمسح، راح على اللونين (نفسه {s['same']} + معاكس {s['opp']})</b>\n"
        else:
            msg += f"• <b>الرقم اللي طاح: {number} - لسه مو معتمد (نفسه {s['same']} + معاكس {s['opp']})</b>\n"
        msg += f"• 👉 <b>لا تلعب، انتظر اللفة الجاية</b>\n"
        if after["qualified"]:
            q_str = " - ".join([str(x) for x in after["qualified"]])
            msg += f"• المعتمدين الحين: {q_str}\n"

    if before["trigger_list"] != after["trigger_list"]:
        msg += f"\n\n🔄 <b>البوت انتبه - تغير!</b>\n"
        if after["qualified"]:
            q_str = " - ".join([str(x) for x in after["qualified"]])
            msg += f"✅ المعتمدين: {q_str}\n"
        else:
            msg += f"✅ المعتمدين: ولا رقم\n"
        if after["waiting"]:
            w_str = " - ".join([str(x) for x in after["waiting"]])
            msg += f"⏳ القريبين: {w_str}\n"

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
