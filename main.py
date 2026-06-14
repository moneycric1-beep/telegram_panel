"""
MONEY SYSTEM - Interactive Telegram Control Bot
================================================

Setup commands inside Telegram:
  /start              - Show welcome and current config
  /firebase <url>     - Set Firebase Database URL
  /key <secret>       - Set Database Secret / Auth key
  /device <id>        - Set Device ID
  /sim <1|2>          - Pick SIM (default SIM 1)
  /channel            - Lock current chat as the source channel
  /status             - Show all current settings
  /list               - List all devices in Firebase /clients
  /reset              - Clear all settings

After /firebase, /device and /channel set:
  Any message in this chat that matches a number-message pattern
  is automatically sent as SMS via the device.

Patterns supported:
  +91XXXXXXXXXX | message text
  To: +91XXXXXX  Message: text

Deploy on Railway:
  Env vars:  BOT_TOKEN  (and optionally OWNER_ID)
"""

import os
import re
import json
import time
import logging
import requests
from threading import Lock
from telegram import Update
from telegram.ext import ApplicationBuilder, ContextTypes, MessageHandler, CommandHandler, filters

# ============== CONFIG ==============
BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
OWNER_ID = os.environ.get("OWNER_ID", "").strip()  # optional - if set, only this user can configure
CONFIG_FILE = os.environ.get("CONFIG_FILE", "/tmp/tgbot_config.json")
START_TIME = int(time.time())

if not BOT_TOKEN:
    print("ERROR: BOT_TOKEN env var required")
    exit(1)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
log = logging.getLogger("tgbot")

# ============== STATE ==============
config_lock = Lock()
config = {
    # per-chat config: { chat_id: { fb_url, fb_key, device_id, sim_index, locked } }
    "chats": {}
}
last_sent = {}  # chat_id -> set of recent dedup keys

# ============== PATTERNS ==============
pattern_simple = re.compile(r"(\+?\d{10,15})\s*\|\s*(.*)")
pattern_rich = re.compile(r"To:\s*(\+?\d{10,15}).*?Message:\s*(.*)", re.DOTALL)

# ============== PERSISTENCE ==============
def load_config():
    global config
    try:
        if os.path.exists(CONFIG_FILE):
            with open(CONFIG_FILE, "r") as f:
                config = json.load(f)
                if "chats" not in config:
                    config["chats"] = {}
            log.info(f"Loaded config: {len(config.get('chats', {}))} chats")
    except Exception as e:
        log.error(f"Load config failed: {e}")
        config = {"chats": {}}


def save_config():
    try:
        with open(CONFIG_FILE, "w") as f:
            json.dump(config, f, indent=2)
    except Exception as e:
        log.error(f"Save config failed: {e}")


def get_chat_config(chat_id: int) -> dict:
    key = str(chat_id)
    with config_lock:
        if key not in config["chats"]:
            config["chats"][key] = {
                "fb_url": "",
                "fb_key": "",
                "device_id": "",
                "sim_index": 0,
                "locked": False
            }
        return config["chats"][key]


def update_chat_config(chat_id: int, **kwargs):
    cfg = get_chat_config(chat_id)
    with config_lock:
        cfg.update(kwargs)
    save_config()


# ============== AUTH ==============
def is_authorized(user_id: int) -> bool:
    if not OWNER_ID:
        return True
    return str(user_id) == OWNER_ID


# ============== FIREBASE HELPERS ==============
def fb_url(base: str, path: str, auth_key: str = "") -> str:
    base = base.rstrip("/")
    url = f"{base}/{path.lstrip('/')}.json"
    if auth_key:
        sep = "&" if "?" in url else "?"
        url = f"{url}{sep}auth={auth_key}"
    return url


def fb_get(base: str, path: str, auth_key: str = "") -> dict | None:
    try:
        r = requests.get(fb_url(base, path, auth_key), timeout=8)
        if r.status_code == 200:
            return r.json()
        log.warning(f"FB GET {path} = {r.status_code}: {r.text[:100]}")
    except Exception as e:
        log.error(f"FB GET error: {e}")
    return None


def fb_patch(base: str, path: str, data: dict, auth_key: str = "") -> bool:
    try:
        r = requests.patch(fb_url(base, path, auth_key), json=data, timeout=8)
        return r.status_code == 200
    except Exception as e:
        log.error(f"FB PATCH error: {e}")
        return False


def resolve_device_key(needle: str, clients: dict) -> str | None:
    """Find a Firebase key matching needle in /clients."""
    if not needle or not clients:
        return None
    if needle in clients:
        return needle
    ln = needle.lower()
    for k in clients:
        if k.lower() == ln:
            return k
    fields = ['model', 'deviceModel', 'name', 'deviceName', 'imei', 'imei1', 'imei2',
              'serial', 'id', 'deviceId', 'phoneNumber', 'sim1Number', 'sim2Number']
    for k, d in clients.items():
        if not isinstance(d, dict):
            continue
        for f in fields:
            v = d.get(f)
            if v and str(v).lower() == ln:
                return k
    for k, d in clients.items():
        if not isinstance(d, dict):
            continue
        for f in fields:
            v = d.get(f)
            if v and ln in str(v).lower():
                return k
    return None


# ============== COMMANDS ==============
async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    chat = update.effective_chat
    if not is_authorized(user.id):
        await update.message.reply_text("⛔ Not authorized.")
        return

    cfg = get_chat_config(chat.id)
    msg = (
        "🤖 *MONEY SYSTEM Control Bot*\n\n"
        "Setup steps:\n"
        "1. `/firebase https://your-project.firebaseio.com`\n"
        "2. `/key YOUR_DATABASE_SECRET`\n"
        "3. `/device DEVICE_ID`\n"
        "4. `/sim 1` or `/sim 2`\n"
        "5. `/channel` (lock this chat as source)\n\n"
        "After setup, just send messages here:\n"
        "`+919876543210 | hello world`\n"
        "or\n"
        "`To: +919876543210\\nMessage: hello`\n\n"
        f"*Current chat ID:* `{chat.id}`\n"
        f"*Configured:* {'✅' if cfg['locked'] else '❌'}"
    )
    await update.message.reply_markdown(msg)


async def cmd_firebase(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update.effective_user.id):
        return
    chat_id = update.effective_chat.id
    if not ctx.args:
        await update.message.reply_text("Usage: /firebase <url>\nExample: /firebase https://yadav-ji-default-rtdb.firebaseio.com")
        return
    url = ctx.args[0].strip().rstrip("/")
    if not url.startswith("http"):
        url = "https://" + url
    update_chat_config(chat_id, fb_url=url)
    await update.message.reply_text(f"✅ Firebase URL saved:\n{url}")


async def cmd_key(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update.effective_user.id):
        return
    chat_id = update.effective_chat.id
    if not ctx.args:
        await update.message.reply_text("Usage: /key <database_secret>\n(Same key your panel uses)")
        return
    key = " ".join(ctx.args).strip()
    update_chat_config(chat_id, fb_key=key)
    masked = key[:6] + "..." + key[-4:] if len(key) > 12 else "***"
    await update.message.reply_text(f"✅ Database secret saved: `{masked}`", parse_mode="Markdown")


async def cmd_device(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update.effective_user.id):
        return
    chat_id = update.effective_chat.id
    if not ctx.args:
        await update.message.reply_text("Usage: /device <id>\nExample: /device V2218")
        return

    cfg = get_chat_config(chat_id)
    raw_id = " ".join(ctx.args).strip()

    # Try to resolve against actual /clients
    if cfg.get("fb_url"):
        clients = fb_get(cfg["fb_url"], "clients", cfg.get("fb_key", ""))
        if not clients:
            update_chat_config(chat_id, device_id=raw_id)
            await update.message.reply_text(
                f"⚠️ Device saved as `{raw_id}` (could not verify Firebase access).\n"
                "Run /list to see all devices.",
                parse_mode="Markdown"
            )
            return

        resolved = resolve_device_key(raw_id, clients)
        if resolved:
            update_chat_config(chat_id, device_id=resolved)
            d = clients.get(resolved, {})
            label = d.get("model") or d.get("name") or resolved
            status = "🟢 online" if d.get("status") == "online" else "⚫ offline"
            await update.message.reply_text(
                f"✅ Device locked: `{resolved}`\nModel: {label}\nStatus: {status}",
                parse_mode="Markdown"
            )
        else:
            await update.message.reply_text(
                f"❌ Device `{raw_id}` not found in /clients.\nUse /list to see all available devices.",
                parse_mode="Markdown"
            )
    else:
        update_chat_config(chat_id, device_id=raw_id)
        await update.message.reply_text(f"✅ Device saved: `{raw_id}` (set /firebase first to verify)", parse_mode="Markdown")


async def cmd_sim(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update.effective_user.id):
        return
    chat_id = update.effective_chat.id
    if not ctx.args or ctx.args[0] not in ("1", "2"):
        await update.message.reply_text("Usage: /sim 1  or  /sim 2")
        return
    sim_index = 0 if ctx.args[0] == "1" else 1
    update_chat_config(chat_id, sim_index=sim_index)
    await update.message.reply_text(f"✅ SIM set to SIM {ctx.args[0]} (index {sim_index})")


async def cmd_channel(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update.effective_user.id):
        return
    chat_id = update.effective_chat.id
    cfg = get_chat_config(chat_id)
    if not cfg.get("fb_url") or not cfg.get("device_id"):
        await update.message.reply_text("⚠️ Set /firebase and /device first.")
        return
    update_chat_config(chat_id, locked=True)
    await update.message.reply_text(
        f"🔒 Locked! Messages in this chat will be auto-relayed.\n\n"
        f"Chat ID: `{chat_id}`\n"
        f"Device:  `{cfg['device_id']}`\n"
        f"SIM:     {cfg['sim_index'] + 1}",
        parse_mode="Markdown"
    )


async def cmd_status(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update.effective_user.id):
        return
    chat_id = update.effective_chat.id
    cfg = get_chat_config(chat_id)
    fb_key = cfg.get("fb_key", "")
    masked = (fb_key[:6] + "..." + fb_key[-4:]) if len(fb_key) > 12 else ("set ✅" if fb_key else "not set")
    msg = (
        "📊 *Current Configuration*\n\n"
        f"Chat ID:    `{chat_id}`\n"
        f"Firebase:   {cfg.get('fb_url', '_(not set)_') or '_(not set)_'}\n"
        f"Auth Key:   {masked}\n"
        f"Device:     `{cfg.get('device_id', '') or '(not set)'}`\n"
        f"SIM:        {cfg.get('sim_index', 0) + 1}\n"
        f"Locked:     {'✅' if cfg.get('locked') else '❌'}"
    )
    await update.message.reply_markdown(msg)


async def cmd_list(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update.effective_user.id):
        return
    chat_id = update.effective_chat.id
    cfg = get_chat_config(chat_id)
    if not cfg.get("fb_url"):
        await update.message.reply_text("⚠️ Set /firebase first.")
        return

    await update.message.reply_text("🔍 Fetching device list...")
    clients = fb_get(cfg["fb_url"], "clients", cfg.get("fb_key", ""))
    if clients is None:
        await update.message.reply_text(
            "❌ Could not read /clients. Check:\n"
            "1. Firebase URL correct?\n"
            "2. Auth key correct? (try /key <secret>)\n"
            "3. Database rules allow read?"
        )
        return
    if not clients:
        await update.message.reply_text("(no devices in /clients)")
        return

    lines = ["📱 *Devices found:*\n"]
    for k, d in list(clients.items())[:50]:
        if not isinstance(d, dict):
            continue
        label = d.get("model") or d.get("name") or k
        status = "🟢" if d.get("status") == "online" else "⚫"
        sim1 = d.get("sim1Number") or d.get("phoneNumber") or "—"
        lines.append(f"{status} `{k}` · {label} · {sim1}")

    msg = "\n".join(lines)
    if len(msg) > 4000:
        msg = msg[:4000] + "\n... (truncated)"
    msg += f"\n\nUse: `/device <id>`"
    await update.message.reply_markdown(msg)


async def cmd_reset(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update.effective_user.id):
        return
    chat_id = update.effective_chat.id
    with config_lock:
        config["chats"].pop(str(chat_id), None)
    save_config()
    last_sent.pop(chat_id, None)
    await update.message.reply_text("🗑️ Config cleared for this chat.")


async def cmd_test(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """Test send: /test +91XXXXXXXXXX | hello"""
    if not is_authorized(update.effective_user.id):
        return
    chat_id = update.effective_chat.id
    cfg = get_chat_config(chat_id)
    if not cfg.get("fb_url") or not cfg.get("device_id"):
        await update.message.reply_text("⚠️ Setup first: /firebase /device /sim")
        return
    if not ctx.args:
        await update.message.reply_text("Usage: /test +919876543210 | test message")
        return

    text = " ".join(ctx.args)
    m = pattern_simple.search(text) or pattern_rich.search(text)
    if not m:
        await update.message.reply_text("❌ Couldn't parse. Use: /test +91xxx | text")
        return

    to = m.group(1).replace(" ", "")
    body = m.group(2).strip().replace("\n", " ")
    success = dispatch_sms(cfg, to, body)
    if success:
        await update.message.reply_text(f"✅ Test sent: {to} → {body[:50]}")
    else:
        await update.message.reply_text("❌ Test send failed (check logs)")


# ============== SMS DISPATCH ==============
def dispatch_sms(cfg: dict, to_number: str, body: str) -> bool:
    payload = {
        "from": cfg.get("sim_index", 0),
        "to": to_number,
        "message": body,
        "isSended": False
    }
    path = f"clients/{cfg['device_id']}/webhookEvent/sendSms"
    return fb_patch(cfg["fb_url"], path, payload, cfg.get("fb_key", ""))


# ============== AUTO RELAY ==============
async def relay_handler(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    if not msg or not msg.text:
        return
    if msg.text.startswith("/"):
        return  # commands handled separately

    # Ignore old messages on cold start
    if msg.date.timestamp() < START_TIME:
        return

    chat_id = update.effective_chat.id
    cfg = get_chat_config(chat_id)

    if not cfg.get("locked"):
        return  # not configured for relay
    if not cfg.get("fb_url") or not cfg.get("device_id"):
        return

    text = msg.text.strip()
    match = pattern_simple.search(text) or pattern_rich.search(text)
    if not match:
        return

    to_number = match.group(1).replace(" ", "")
    sms_body = match.group(2).strip().replace("\n", " ")
    if not to_number or not sms_body:
        return

    # Dedup
    key = f"{to_number}|{sms_body}"
    if chat_id not in last_sent:
        last_sent[chat_id] = set()
    if key in last_sent[chat_id]:
        return
    last_sent[chat_id].add(key)
    if len(last_sent[chat_id]) > 200:
        last_sent[chat_id] = set(list(last_sent[chat_id])[-100:])

    log.info(f"[{chat_id}] {to_number} → {sms_body[:50]}")
    success = dispatch_sms(cfg, to_number, sms_body)

    try:
        if success:
            await msg.reply_text(f"✅ {to_number}", quote=True)
        else:
            await msg.reply_text("❌ Send failed (check Firebase auth/rules)", quote=True)
    except Exception:
        pass


# ============== ERROR HANDLER ==============
async def on_error(update: object, ctx: ContextTypes.DEFAULT_TYPE):
    log.error(f"Update {update} caused error: {ctx.error}")


# ============== MAIN ==============
def main():
    load_config()
    log.info("🤖 MONEY SYSTEM Control Bot starting...")

    app = ApplicationBuilder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", cmd_start))
    app.add_handler(CommandHandler("firebase", cmd_firebase))
    app.add_handler(CommandHandler("key", cmd_key))
    app.add_handler(CommandHandler("device", cmd_device))
    app.add_handler(CommandHandler("sim", cmd_sim))
    app.add_handler(CommandHandler("channel", cmd_channel))
    app.add_handler(CommandHandler("status", cmd_status))
    app.add_handler(CommandHandler("list", cmd_list))
    app.add_handler(CommandHandler("reset", cmd_reset))
    app.add_handler(CommandHandler("test", cmd_test))

    app.add_handler(MessageHandler(filters.TEXT & (~filters.COMMAND), relay_handler))
    app.add_error_handler(on_error)

    log.info("✅ Bot ready. Polling...")
    app.run_polling(drop_pending_updates=True, allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
