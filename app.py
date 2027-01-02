# -*- coding: utf-8 -*-
"""Roulette bot — V534 (كل الأعمدة + رقم كل عمود فوقه وجنبه)."""
from __future__ import annotations
import hmac, html, json, logging, os, re, secrets, sqlite3, time, unicodedata
from typing import Any
import requests
from flask import Flask, abort, request

BOT_VERSION = "V534-COLS"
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

# ===== الأعمدة الثلاثة + أرقامها =====
COLS = {
    1: {1, 4, 7, 10, 13, 16, 19, 22, 25, 28, 31, 34},
    2: {2, 5, 8, 11, 14, 17, 20, 23, 26, 29, 32, 35},
    3: {3, 6, 9, 12, 15, 18, 21, 24, 27, 30, 33, 36},
}
COL_NUMS = {
    1: "1 - 4 - 7 - 10 - 13 - 16 - 19 - 22 - 25 - 28 - 31 - 34",
    2: "2 - 5 - 8 - 11 - 14 - 17 - 20 - 23 - 26 - 29 - 32 - 35",
    3: "3 - 6 - 9 - 12 - 15 - 18 - 21 - 24 - 27 - 30 - 33 - 36",
}
COL_LABEL = {
    1: "عمود 1 [1,4,7,10,13,16,19,22,25,28,31,34]",
    2: "عمود 2 [2,5,8,11,14,17,20,23,26,29,32,35]",
    3: "عمود 3 [3,6,9,12,15,18,21,24,27,30,33,36]",
}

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
def get_column(n: int) -> int:
    for c, s in COLS.items():
        if n in s: return c
    return 0

def get_window(history: list[int]):
    return history[-WINDOW:] if len(history) > WINDOW else history

def get_col_stats(history: list[int], col: int):
    h = get_window(history)
    s = COLS[col]
    cur_gap = 0
    for i in range(len(h)-1, -1, -1):
        if h[i] in s: break
        cur_gap += 1
    gaps = []
    cur = 0
    for n in h:
        if n in s:
            gaps.append(cur); cur = 0
        else:
            cur += 1
    longest = max(gaps) if gaps else 0
    dist = {4:0, 5:0, 6:0, 7:0, 8:0, 9:0, 10:0}
    for g in gaps:
        if g in dist: dist[g] += 1
    hits = sum(1 for n in h if n in s)
    return {"cur": cur_gap, "longest": longest, "dist": dist, "hits": hits, "total": len(h)}

def get_signal(cur: int) -> str:
    if cur >= 4 and cur <= 6: return "🎯 العب"
    if cur > 6: return "🔥 العب - طويل"
    return "⏳ انتظر"

def format_all_cols(history: list[int]) -> str:
    s1 = get_col_stats(history, 1)
    s2 = get_col_stats(history, 2)
    s3 = get_col_stats(history, 3)
    total = s1["total"]
    msg = f"<b>📊 كل الأعمدة (اخر {WINDOW} لفة) - صفحة وحدة</b>\n\n"
    # كل عمود فوقه رقمه
    msg += "<b>--- عمود 1 ---</b>\n"
    msg += f"{COL_NUMS[1]}\n"
    msg += f"طاح: {s1['hits']}/{total} | غياب الآن: {s1['cur']} | أطول غياب: {s1['longest']} | {get_signal(s1['cur'])}\n\n"
    msg += "<b>--- عمود 2 ---</b>\n"
    msg += f"{COL_NUMS[2]}\n"
    msg += f"طاح: {s2['hits']}/{total} | غياب الآن: {s2['cur']} | أطول غياب: {s2['longest']} | {get_signal(s2['cur'])}\n\n"
    msg += "<b>--- عمود 3 ---</b>\n"
    msg += f"{COL_NUMS[3]}\n"
    msg += f"طاح: {s3['hits']}/{total} | غياب الآن: {s3['cur']} | أطول غياب: {s3['longest']} | {get_signal(s3['cur'])}\n\n"
    msg += "<b>توزيع الغيابات جنب بعض:</b>\n"
    msg += f"<b>غياب | {COL_LABEL[1]} | {COL_LABEL[2]} | {COL_LABEL[3]}</b>\n"
    for k in [4,5,6,7,8,9,10]:
        msg += f"غياب {k} | {s1['dist'][k]} | {s2['dist'][k]} | {s3['dist'][k]}\n"
    msg += "\n"
    best = []
    for c, s in [(1,s1),(2,s2),(3,s3)]:
        if s["cur"] >= 4:
            best.append(f"عمود {c} [{COL_NUMS[c]}] (غايب {s['cur']})")
    if best:
        msg += f"🎯 <b>العب الآن:</b>\n" + "\n".join(best)
    else:
        msg += "⏳ <b>انتظر - ما في عمود غايب 4 أو أكثر</b>"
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
        f"✅ الفكرة: كل الأعمدة جنب بعض - وكل عمود فوقه رقمه\n"
        f"عمود 1: {COL_NUMS[1]}\n"
        f"عمود 2: {COL_NUMS[2]}\n"
        f"عمود 3: {COL_NUMS[3]}\n\n"
        f"إذا غاب أي عمود 4 لفات أو أكثر = إشارة العب 🎯\n\n"
        f"🟢 علامة خضرا: ارسل الرقم مع x مثال: 28x\n\n"
        f"1) أرسل السجل كاملاً ({WINDOW} لفة)\n"
        f"2) بعدها كل لفة كرقم واحد\n"
        f"3) /cols = كل الأعمدة جنب بعض\n"
        f"4) /all = كل الأعمدة جنب بعض\n\n/start /all /cols /help")

def send_green_alert(chat_id: str, green_num: int):
    mention = f"@{MENTION_USER} " if MENTION_USER else ""
    dz = get_dozen(green_num); dz_name = get_dozen_name(dz) if dz != 0 else "صفر"; dz_ex = get_dozen_range(dz) if dz != 0 else ""
    col = get_column(green_num)
    if col:
        col_txt = f"عمود {col} [{COL_NUMS[col]}]"
    else:
        col_txt = "صفر - مو عمود"
    send(chat_id, f"🟢🟢🟢🟢🟢🟢🟢🟢\n<b>{mention}تنبيه علامة خضرا!</b>\n🟢🟢🟢🟢🟢🟢🟢🟢\n\n{format_number_with_line(green_num)}\n\n📍 <b>الرقم:</b> {green_num} عليه علامة خضرا 100x\n📦 <b>دزينته:</b> الدزينة {dz_name} ({dz_ex})\n📊 <b>عموده:</b> {col_txt}\n\n👉 <b>انتبه! العلامة الخضرا طاحت على {green_num}</b>\n{mention}")

def handle_new_history(chat_id: str, numbers: list[int]) -> None:
    save_user(chat_id, history=numbers)
    send(chat_id, f"<b>{BOT_VERSION} — تم التفعيل</b>\n📚 {len(numbers)} لفة (يحسب من اخر {WINDOW})\n⏳ جاري حساب كل الأعمدة...")
    send(chat_id, format_all_cols(numbers))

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
    col = get_column(number)
    msg = f"{format_number_with_line(number)}\n✅ {number}"
    if col:
        msg += f"\n📊 <b>هذا {COL_LABEL[col]}</b>"
    else:
        msg += "\n📊 هذا صفر - مو عمود"
    msg += f"\n\n{format_all_cols(history)}"
    msg += f"\n\n📩 لتشوف كل الأعمدة ارسل /cols"
    send(chat_id, msg)

def process(message: dict[str, Any], update_id: str) -> None:
    chat = message.get("chat")
    if not isinstance(chat, dict) or "id" not in chat: return
    chat_id = str(chat["id"]); text = (message.get("text") or "").strip()
    if not text: return
    if text in ("/start", "/help"):
        if text == "/start": reset_user(chat_id)
        send(chat_id, help_text()); return
    user = get_user(chat_id); history = json.loads(user["history"])
    if text in ("/cols", "/col3", "/all", "/status"):
        if len(history) < 10:
            send(chat_id, f"{BOT_VERSION}: أرسل السجل أولاً."); return
        send(chat_id, format_all_cols(history)); return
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
