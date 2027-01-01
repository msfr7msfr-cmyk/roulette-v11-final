# -*- coding: utf-8 -*-
"""Roulette bot — V532 (نيبر 7 ارقام + الرقم بالنص اخضر)."""
from __future__ import annotations
import hmac, html, json, logging, os, re, secrets, sqlite3, time, unicodedata
from typing import Any
import requests
from flask import Flask, abort, request

BOT_VERSION = "V532"
TOKEN = os.getenv("BOT_TOKEN", "").strip()
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "").strip()
DB_FILE = os.getenv("DATABASE_PATH", "roulette.sqlite3")
PORT = int(os.getenv("PORT", "5000"))
MENTION_USER = os.getenv("MENTION_USER", "").strip()
WINDOW = 175

app = Flask(__name__)
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
log = logging.getLogger("roulette_bot")
HTTP = requests.Session()

RED_NUMBERS = {1, 3, 5, 7, 9, 12, 14, 16, 18, 19, 21, 23, 25, 27, 30, 32, 34, 36}
BLACK_NUMBERS = {2, 4, 6, 8, 10, 11, 13, 15, 17, 20, 22, 24, 26, 28, 29, 31, 33, 35}

# تقسيم النيابر - نبدأ من الصفر - كل نيبر 7 ارقام على ترتيب العجلة
NEIGHBOURS = {
    1: [0, 32, 15, 19, 4, 21, 2],
    2: [25, 17, 34, 6, 27, 13, 36],
    3: [11, 30, 8, 23, 10, 5, 24],
    4: [16, 33, 1, 20, 14, 31, 9],
    5: [22, 18, 29, 7, 28, 12, 35],
    6: [3, 26],
}
NUM_TO_NEIGHBOUR = {}
for _g, _nums in NEIGHBOURS.items():
    for _n in _nums:
        NUM_TO_NEIGHBOUR[_n] = _g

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

# V532: الرقم اللي بالنص اخضر
def get_middle_number(g: int):
    nums = NEIGHBOURS[g]
    if len(nums) == 7:
        return nums[3]
    return None

def format_neighbour_nums(g: int) -> str:
    nums = NEIGHBOURS[g]
    if len(nums) == 7:
        mid = nums[3]
        parts = []
        for i, n in enumerate(nums):
            if i == 3:
                parts.append(f"🟢<b>{n}</b>🟢")
            else:
                parts.append(str(n))
        return " - ".join(parts)
    return " - ".join(map(str, nums))

def format_neighbour_nums_plain(g: int) -> str:
    return " - ".join(map(str, NEIGHBOURS[g]))

def get_window(history: list[int]):
    return history[-WINDOW:] if len(history) > WINDOW else history

def get_neighbour(n: int) -> int:
    return NUM_TO_NEIGHBOUR.get(n, 0)

def get_neighbour_stats(history: list[int]):
    h = get_window(history)
    stats = {}
    for g in range(1, 7):
        total = 0; same = 0
        for i in range(len(h) - 1):
            if get_neighbour(h[i]) == g:
                total += 1
                if get_neighbour(h[i + 1]) == g:
                    same += 1
        rate = (same / total * 100) if total else 0
        stats[g] = {"total": total, "same": same, "rate": rate}
    return stats

def get_strong_neighbour(history: list[int]):
    stats = get_neighbour_stats(history)
    # نيبر واحد قوي بس: الاعلى نسبة رجوع على نفسه
    strong = max(range(1, 7), key=lambda g: (stats[g]["rate"], stats[g]["same"]))
    return strong, stats

def get_transitions(history: list[int], g: int):
    h = get_window(history)
    counts: dict[int, int] = {}
    for i in range(len(h) - 1):
        if get_neighbour(h[i]) == g:
            nxt = get_neighbour(h[i + 1])
            counts[nxt] = counts.get(nxt, 0) + 1
    sorted_counts = sorted(counts.items(), key=lambda x: -x[1])
    return sorted_counts

def get_top_destination(history: list[int], g: int):
    trans = get_transitions(history, g)
    if not trans:
        return None, 0, []
    return trans[0][0], trans[0][1], trans

def format_strong_info(history: list[int]) -> str:
    strong, stats = get_strong_neighbour(history)
    top_dest, top_count, trans = get_top_destination(history, strong)
    mid = get_middle_number(strong)
    lines = []
    for g in range(1, 7):
        s = stats[g]
        mark = " 🔥 القوي" if g == strong else ""
        lines.append(f"نيبر {g}: {format_neighbour_nums(g)} | {s['same']}/{s['total']} = {s['rate']:.1f}%{mark}")
    msg = f"<b>النيبر القوي (اخر {WINDOW} لفة): نيبر {strong} 🔥</b>\n{format_neighbour_nums(strong)}"
    if mid is not None:
        msg += f"\n🟢 الرقم اللي بالنص: <b>{mid}</b> 🟢"
    msg += "\n\n" + "\n".join(lines)
    if top_dest is not None:
        msg += f"\n\n<b>بعد ما يطيح نيبر {strong}، اكثر شي يروح لـ:</b>\n🔥 <b>نيبر {top_dest}</b> 👉 {top_count} مرة\n{format_neighbour_nums(top_dest)}"
        if len(trans) > 1:
            msg += "\n\n<b>كل الوجهات بعد نيبر القوي:</b>"
            for dest, cnt in trans:
                msg += f"\nنيبر {dest}: {cnt} مرة - {format_neighbour_nums(dest)}"
    return msg

def format_neighbour_for_number(n: int, history: list[int]) -> str:
    strong, stats = get_strong_neighbour(history)
    g = get_neighbour(n)
    s = stats[g]
    if g != strong:
        return (f"❌ <b>{n} من نيبر {g}</b>\n{format_neighbour_nums(g)}\n"
                f"هذا مو النيبر القوي - النيبر القوي: <b>نيبر {strong} 🔥</b>\n{format_neighbour_nums(strong)}\n\n"
                f"نيبر {g}: {s['same']}/{s['total']} = {s['rate']:.1f}%")
    top_dest, top_count, trans = get_top_destination(history, g)
    mid = get_middle_number(g)
    msg = (f"✅ <b>{n} من النيبر القوي 🔥</b>\n"
           f"<b>نيبر {g}:</b> {format_neighbour_nums(g)}\n")
    if mid is not None:
        msg += f"🟢 الرقم اللي بالنص: <b>{mid}</b> 🟢\n"
    msg += f"📊 طاح {s['total']} مرة، رجع على نفسه {s['same']} مرة = {s['rate']:.1f}%\n\n"
    if top_dest is not None:
        msg += f"<b>بعد ما يطيح نيبر {g}، اكثر شي يروح لـ:</b>\n🔥 <b>نيبر {top_dest}</b> 👉 {top_count} مرة\n{format_neighbour_nums(top_dest)}\n\n<b>كل الوجهات:</b>"
        for dest, cnt in trans:
            msg += f"\nنيبر {dest}: {cnt} مرة"
    return msg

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
        c.execute("DELETE FROM updates_seen WHERE ts < ?", (int(time.time()) - 7 * 86400,))
def get_user(chat_id: str) -> dict[str, Any]:
    with connect_db() as c:
        row = c.execute("SELECT * FROM users WHERE chat_id=?", (str(chat_id),)).fetchone()
        if row is None:
            c.execute("INSERT INTO users(chat_id) VALUES(?)", (str(chat_id),)); c.commit()
            row = c.execute("SELECT * FROM users WHERE chat_id=?", (str(chat_id),)).fetchone()
        return dict(row)
def save_user(chat_id: str, **vals: Any) -> None:
    allowed = {"history"}; json_f = {"history"}
    fields, params = [], []
    for k, v in vals.items():
        if k not in allowed: continue
        if k in json_f: v = json.dumps(v, ensure_ascii=False)
        fields.append(f"{k}=?"); params.append(v)
    if not fields: return
    params.append(str(chat_id))
    with connect_db() as c: c.execute(f"UPDATE users SET {', '.join(fields)} WHERE chat_id=?", params)
def reset_user(chat_id: str) -> None:
    with connect_db() as c: c.execute("INSERT INTO users(chat_id) VALUES(?) ON CONFLICT(chat_id) DO UPDATE SET history='[]'", (str(chat_id),))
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
        f"✅ الفكرة: نيبر واحد قوي بس - كل نيبر 7 ارقام\n"
        f"نيبر 1: {format_neighbour_nums(1)}\n"
        f"نيبر 2: {format_neighbour_nums(2)}\n"
        f"نيبر 3: {format_neighbour_nums(3)}\n"
        f"نيبر 4: {format_neighbour_nums(4)}\n"
        f"نيبر 5: {format_neighbour_nums(5)}\n"
        f"نيبر 6: {format_neighbour_nums(6)}\n\n"
        f"🟢 الرقم اللي بالنص (الرابع) يكون اخضر\n"
        f"من اخر {WINDOW} لفة، اي نيبر يرجع على نفسه اكثر = النيبر القوي 🔥\n"
        f"وبعد ما يطيح النيبر القوي، يقول لك وين يروح اكثر شي\n\n"
        f"🟢 علامة خضرا: ارسل الرقم مع x مثال: 28x\n\n"
        f"1) أرسل السجل كاملاً ({WINDOW} لفة)\n"
        f"2) بعدها كل لفة كرقم واحد\n"
        f"3) /all = النيبر القوي + وين يروح اكثر شي\n"
        f"4) /went 20 = شنو نيبر 20 ووين يروح\n"
        f"5) /strong = شنو النيبر القوي الحين\n\n/start /all /strong /help")

def send_green_alert(chat_id: str, green_num: int):
    mention = f"@{MENTION_USER} " if MENTION_USER else ""
    dz = get_dozen(green_num); dz_name = get_dozen_name(dz) if dz != 0 else "صفر"; dz_ex = get_dozen_range(dz) if dz != 0 else ""
    g = get_neighbour(green_num)
    send(chat_id, f"🟢🟢🟢🟢🟢🟢🟢🟢\n<b>{mention}تنبيه علامة خضرا!</b>\n🟢🟢🟢🟢🟢🟢🟢🟢\n\n{format_number_with_line(green_num)}\n\n📍 <b>الرقم:</b> {green_num} عليه علامة خضرا 100x\n📦 <b>دزينته:</b> الدزينة {dz_name} ({dz_ex})\n🧭 <b>نيبره:</b> نيبر {g} - {format_neighbour_nums(g)}\n\n👉 <b>انتبه! العلامة الخضرا طاحت على {green_num}</b>\n{mention}")

def handle_new_history(chat_id: str, numbers: list[int]) -> None:
    save_user(chat_id, history=numbers)
    send(chat_id, f"<b>{BOT_VERSION} — تم التفعيل</b>\n📚 {len(numbers)} لفة (يحسب من اخر {WINDOW})\n⏳ جاري حساب النيبر القوي...")
    send(chat_id, format_strong_info(numbers))

def handle_spin(chat_id: str, update_id: str, number: int, is_green: bool = False) -> None:
    if not claim_update(update_id):
        send(chat_id, f"⚠️ {BOT_VERSION}: هذه الدورة سُجّلت مسبقاً."); return
    user = get_user(chat_id)
    history_before = json.loads(user["history"])
    if len(history_before) < 10:
        send(chat_id, f"⚠️ {BOT_VERSION}: أرسل السجل أولاً."); return
    if is_green: send_green_alert(chat_id, number)
    history = history_before + [number]
    save_user(chat_id, history=history)
    strong, _ = get_strong_neighbour(history_before)
    g = get_neighbour(number)
    is_strong = (g == strong)
    msg = f"{format_number_with_line(number)}\n✅ {number} (نيبر {g})"
    if is_strong:
        msg += f"\n🔥 <b>هذا النيبر القوي!</b>"
    else:
        msg += f"\n❌ هذا مو النيبر القوي - النيبر القوي: نيبر {strong}"
    msg += f"\n\n{format_neighbour_for_number(number, history_before)}"
    msg += f"\n\n📩 لتشوف النيبر القوي ارسل /strong"
    send(chat_id, msg)

def process(message: dict[str, Any], update_id: str) -> None:
    chat = message.get("chat")
    if not isinstance(chat, dict) or "id" not in chat: return
    chat_id = str(chat["id"]); text = (message.get("text") or "").strip()
    if not text: return
    if text in ("/start", "/help"):
        if text == "/start": reset_user(chat_id)
        send(chat_id, help_text()); return
    if text.lower().startswith("/went"):
        parts = text.split()
        if len(parts) == 2 and parts[1].isdigit():
            n = int(parts[1])
            if 0 <= n <= 36:
                user = get_user(chat_id); history = json.loads(user["history"])
                if len(history) < 10:
                    send(chat_id, f"{BOT_VERSION}: أرسل السجل أولاً."); return
                send(chat_id, format_neighbour_for_number(n, history)); return
        send(chat_id, "استخدم: /went 20"); return
    user = get_user(chat_id); history = json.loads(user["history"])
    if text == "/strong":
        if len(history) < 10:
            send(chat_id, f"{BOT_VERSION}: أرسل السجل أولاً."); return
        send(chat_id, format_strong_info(history)); return
    if text == "/all" or text == "/status":
        if len(history) < 10:
            send(chat_id, f"{BOT_VERSION}: أرسل السجل أولاً."); return
        send(chat_id, format_strong_info(history)); return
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
