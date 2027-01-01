# -*- coding: utf-8 -*-
"""Roulette bot — V523 (اخوان 77-88-99 + ما راح لها)."""
from __future__ import annotations
import hmac, html, json, logging, os, re, secrets, sqlite3, time, unicodedata
from typing import Any
import requests
from flask import Flask, abort, request

BOT_VERSION = "V523"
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
NEED = 10

BROTHER_77 = [14, 17, 20, 23]
BROTHER_88 = [25, 28, 31, 34]
BROTHER_99 = [27, 30, 33, 36]
BROTHERS = BROTHER_77 + BROTHER_88 + BROTHER_99
BROTHER_77_SET = set(BROTHER_77)
BROTHER_88_SET = set(BROTHER_88)
BROTHER_99_SET = set(BROTHER_99)
BROTHERS_SET = set(BROTHERS)
BROTHER_SETS = {77: BROTHER_77_SET, 88: BROTHER_88_SET, 99: BROTHER_99_SET}

ENEMIES = {
    1: [1, 4, 7, 10],
    2: [13, 16, 19, 22],
    3: [2, 5, 8, 11],
    4: [26, 29, 32, 35],
    5: [15, 18, 21, 24],
    6: [3, 6, 9, 12],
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
def format_number_with_line(n: int) -> str:
    return f"{get_color_ar(get_color(n))} <b>{n}</b>\n{get_color_line(n)}"
def get_group_name(n: int) -> str:
    if n in BROTHER_77_SET: return "اخوان 77"
    if n in BROTHER_88_SET: return "اخوان 88"
    if n in BROTHER_99_SET: return "اخوان 99"
    for k, v in ENEMIES.items():
        if n in v: return f"عدو {k}"
    return "صفر"

# V523: ما راح لها فقط
# ناخذ اخر 300 لفة، نشوف وين راح الرقم، والباقي هو اللي ما راح له
def get_never_went_to(history: list[int], n: int):
    h = history[-300:] if len(history) > 300 else history
    went = set()
    count = 0
    for i in range(len(h) - 1):
        if h[i] == n:
            went.add(h[i + 1])
            count += 1
    never = [x for x in range(0, 37) if x not in went]
    return never, went, count

def format_never(n: int, history: list[int]) -> str:
    never, went, count = get_never_went_to(history, n)
    if count == 0:
        return f"❌ {n} للحين ما طاح ولا مرة في السجل"
    lines = [f"🚫 <b>{n} ما راح لـ ({len(never)} رقم):</b>"]
    lines.append(" - ".join(map(str, never)))
    lines.append(f"📊 طاح {n} قبل كذا {count} مرة، وراح لـ {len(went)} رقم بس")
    return "\n".join(lines)

def get_streaks(history: list[int]):
    streaks = {}
    for k, s in ENEMIES_SET.items():
        d = {77: 0, 88: 0, 99: 0}
        for i in range(len(history) - 1):
            if history[i] in s:
                for b in [77, 88, 99]:
                    d[b] = 0 if history[i + 1] in BROTHER_SETS[b] else d[b] + 1
        streaks[k] = d
    return streaks

def short_enemy_msg(k: int, emoji: str = "🚨") -> str:
    lines = [f"{emoji} <b>عدو {k}</b>"]
    for n in ENEMIES[k]:
        lines.append(f"{n}")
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
    return (f"<b>بوت الروليت — {BOT_VERSION}</b>\n\n"
        f"👥 اخوان 77: 14 - 17 - 20 - 23\n"
        f"👥 اخوان 88: 25 - 28 - 31 - 34\n"
        f"👥 اخوان 99: 27 - 30 - 33 - 36\n"
        f"⚔️ عدو 1: 1 - 4 - 7 - 10\n"
        f"⚔️ عدو 2: 13 - 16 - 19 - 22\n"
        f"⚔️ عدو 3: 2 - 5 - 8 - 11\n"
        f"⚔️ عدو 4: 26 - 29 - 32 - 35\n"
        f"⚔️ عدو 5: 15 - 18 - 21 - 24\n"
        f"⚔️ عدو 6: 3 - 6 - 9 - 12\n\n"
        f"🚫 ما راح لها: اذا طاح 20، البوت يقول بس الارقام اللي 20 ما راح لها\n"
        f"📩 لمعرفة اي رقم: ارسل /nogo 20\n"
        f"🚨 بعد 10 كل الرسايل كبيره\n\n"
        f"🟢 علامة خضرا: ارسل الرقم مع x مثال: 28x\n\n"
        f"1) أرسل السجل كاملاً\n2) بعدها كل لفة كرقم واحد\n3) /status = وضع الأعداء\n4) /nogo 20 = وين ما راح 20\n\n/start /status /help")

def send_green_alert(chat_id: str, green_num: int):
    mention = f"@{MENTION_USER} " if MENTION_USER else ""
    dz = get_dozen(green_num); dz_name = get_dozen_name(dz) if dz != 0 else "صفر"; dz_ex = get_dozen_range(dz) if dz != 0 else ""
    send(chat_id, f"🟢🟢🟢🟢🟢🟢🟢🟢\n<b>{mention}تنبيه علامة خضرا!</b>\n🟢🟢🟢🟢🟢🟢🟢🟢\n\n{format_number_with_line(green_num)}\n\n📍 <b>الرقم:</b> {green_num} عليه علامة خضرا 100x\n📦 <b>دزينته:</b> الدزينة {dz_name} ({dz_ex})\n\n👉 <b>انتبه! العلامة الخضرا طاحت على {green_num}</b>\n{mention}")

def handle_new_history(chat_id: str, numbers: list[int]) -> None:
    save_user(chat_id, history=numbers, loss_streak=0, pending_avoid=[])
    streaks = get_streaks(numbers)
    lines = [f"<b>{BOT_VERSION} — تم التفعيل</b>", f"📚 {len(numbers)} لفة"]
    alerted = []
    for k in range(1, 7):
        for b in [77, 88, 99]:
            if streaks[k][b] >= NEED: alerted.append((k, b, streaks[k][b]))
    if alerted:
        lines.append("")
        for k, b, s in alerted:
            lines.append(short_enemy_msg(k, "🚨"))
            lines.append(f"طاح وخرج ولم يذهب الي الاخوان {b} {s} مرات")
            lines.append("")
    else:
        lines.append("✅ ما في عدو وصل 10")
    # اخر رقم طاح - وين ما راح
    if numbers:
        lines.append("")
        lines.append(format_never(numbers[-1], numbers))
    send(chat_id, "\n".join(lines))

def handle_spin(chat_id: str, update_id: str, number: int, is_green: bool = False) -> None:
    if not claim_update(update_id):
        send(chat_id, f"⚠️ {BOT_VERSION}: هذه الدورة سُجّلت مسبقاً."); return
    user = get_user(chat_id)
    history_before = json.loads(user["history"])
    if len(history_before) < 10:
        send(chat_id, f"⚠️ {BOT_VERSION}: أرسل السجل أولاً."); return
    if is_green: send_green_alert(chat_id, number)

    history = history_before + [number]
    save_user(chat_id, history=history, loss_streak=0, pending_avoid=[])
    after = get_streaks(history)

    group = get_group_name(number)
    prev_num = history_before[-1]
    prev_group = get_group_name(prev_num)

    msg = f"{format_number_with_line(number)}\n✅ {number} - {group}"

    if "عدو" in prev_group:
        k = int(prev_group.split()[-1])
        s77 = after[k][77]; s88 = after[k][88]; s99 = after[k][99]
        if number in BROTHER_77_SET:
            msg += f"\nعدو {k} راح للاخوان 77 ✅ صار 0"
            msg += f"\nعدو {k} ماراح علي الاخوان 88 {s88} مرات"
            msg += f"\nعدو {k} ماراح علي الاخوان 99 {s99} مرات"
        elif number in BROTHER_88_SET:
            msg += f"\nعدو {k} ماراح علي الاخوان 77 {s77} مرات"
            msg += f"\nعدو {k} راح للاخوان 88 ✅ صار 0"
            msg += f"\nعدو {k} ماراح علي الاخوان 99 {s99} مرات"
        elif number in BROTHER_99_SET:
            msg += f"\nعدو {k} ماراح علي الاخوان 77 {s77} مرات"
            msg += f"\nعدو {k} ماراح علي الاخوان 88 {s88} مرات"
            msg += f"\nعدو {k} راح للاخوان 99 ✅ صار 0"
        else:
            msg += f"\nعدو {k} ماراح علي الاخوان 77 {s77} مرات"
            msg += f"\nعدو {k} ماراح علي الاخوان 88 {s88} مرات"
            msg += f"\nعدو {k} ماراح علي الاخوان 99 {s99} مرات"
    else:
        msg += f"\n{prev_num} 👉 {number} = اللفة اللي قبلها كانت {prev_group}"

    # V523: بس اللي ما راح لها - للرقم اللي طاح الحين
    msg += f"\n\n{format_never(number, history_before)}"

    active = []
    for k in range(1, 7):
        for b in [77, 88, 99]:
            if after[k][b] >= NEED: active.append((k, b, after[k][b]))
    if active:
        for k, b, s in active:
            msg += f"\n\n{short_enemy_msg(k, '🚨')}"
            msg += f"\nطاح وخرج ولم يذهب الي الاخوان {b} {s} مرات"

    send(chat_id, msg)

def handle_status(chat_id: str, history: list[int]) -> None:
    if len(history) < 10:
        send(chat_id, f"{BOT_VERSION}: أرسل السجل أولاً."); return
    streaks = get_streaks(history)
    lines = ["<b>الأعداء - كل اخوان بروحه:</b>"]
    for k in range(1, 7):
        nums = " - ".join(map(str, ENEMIES[k]))
        lines.append(f"عدو {k}: {nums}")
        for b in [77, 88, 99]:
            s = streaks[k][b]
            lines.append(f"  👉 اخوان {b} = {s} {'🚨' if s >= NEED else ''}")
    if history:
        lines.append("")
        lines.append(format_never(history[-1], history))
    send(chat_id, "\n".join(lines))

def process(message: dict[str, Any], update_id: str) -> None:
    chat = message.get("chat")
    if not isinstance(chat, dict) or "id" not in chat: return
    chat_id = str(chat["id"]); text = (message.get("text") or "").strip()
    if not text: return
    if text in ("/start", "/help"):
        if text == "/start": reset_user(chat_id)
        send(chat_id, help_text()); return
    # /nogo 20
    if text.lower().startswith("/nogo"):
        parts = text.split()
        if len(parts) == 2 and parts[1].isdigit():
            n = int(parts[1])
            if 0 <= n <= 36:
                user = get_user(chat_id); history = json.loads(user["history"])
                if len(history) < 10:
                    send(chat_id, f"{BOT_VERSION}: أرسل السجل أولاً."); return
                send(chat_id, format_never(n, history)); return
        send(chat_id, "استخدم: /nogo 20"); return
    user = get_user(chat_id); history = json.loads(user["history"])
    if text == "/status": handle_status(chat_id, history); return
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
