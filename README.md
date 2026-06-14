# 🤖 MONEY SYSTEM - Telegram Control Bot

Interactive Telegram bot to relay messages as SMS via Firebase.
**No web panel needed.** Just the bot.

---

## 🎯 What It Does

1. You send Firebase URL + Device ID to the bot via commands
2. Lock a channel/chat as the source
3. Any message in that chat that matches `+91xxx | text` is **instantly sent as SMS** through your device

Same logic as your `tgtoken.py` script, but interactive and multi-device.

---

## 🚀 Deploy to Railway

### Step 1: Create Bot

1. Open `@BotFather` on Telegram
2. Send `/newbot`
3. Choose name and username
4. Copy the **Bot Token** (looks like `7865158834:AAEZJP...`)

### Step 2: Push to GitHub

```bash
cd tg-control-bot
git init
git add .
git commit -m "TG Control Bot"
git remote add origin YOUR_GITHUB_REPO
git push -u origin main
```

### Step 3: Deploy on Railway

1. Go to https://railway.app
2. **New Project** → **Deploy from GitHub repo**
3. Select your `tg-control-bot` repo
4. Click **Deploy**

### Step 4: Add Environment Variables

In Railway → **Variables** tab, add:

| Variable | Required | Description |
|----------|----------|-------------|
| `BOT_TOKEN` | ✅ Yes | Telegram bot token from @BotFather |
| `OWNER_ID` | optional | Your Telegram user ID (only this user can configure) |

**Get your OWNER_ID**: send `/start` to `@userinfobot` on Telegram.

### Step 5: Wait for Deploy

Logs should show:
```
🤖 MONEY SYSTEM Control Bot starting...
✅ Bot ready. Polling...
```

---

## 💬 Use the Bot

Open your bot on Telegram (search for the username you created).

### Setup Commands

```
/start                                            # show help
/firebase https://yadav-ji-default-rtdb.firebaseio.com
/key YOUR_DATABASE_SECRET                         # auth key your panel uses
/list                                             # see all devices
/device V2218                                     # pick one
/sim 1                                            # or /sim 2
/channel                                          # lock this chat as source
/status                                           # show config
```

### Test

```
/test +919876543210 | hello world
```

If it works, you'll see:
```
✅ Test sent: +919876543210 → hello world
```

### Auto Relay

After `/channel` is set, just send messages in this chat:

```
+919876543210 | Your OTP is 123456
```

Bot will reply with:
```
✅ +919876543210
```

And SMS goes out instantly via your device.

---

## 📋 Supported Message Formats

**Format 1:**
```
+919876543210 | Hello world
```

**Format 2:**
```
To: +919876543210
Message: Hello world
```

---

## 🔐 Multi-Device / Multi-Chat

The bot stores config **per chat**, so:
- Personal chat → device A, SIM 1
- Group #1 → device B, SIM 2
- Channel → device C, SIM 1

Each chat is independent. Run as many as you want with one bot.

---

## ⚙️ Commands Reference

| Command | Description |
|---------|-------------|
| `/start` or `/help` | Show welcome and instructions |
| `/firebase <url>` | Set Firebase Realtime Database URL |
| `/key <secret>` | Set Database Secret / auth key |
| `/list` | List all devices in `/clients` |
| `/device <id>` | Pick which device to relay through |
| `/sim 1` or `/sim 2` | Pick SIM card |
| `/channel` | Lock current chat as relay source |
| `/status` | Show current config |
| `/test <pattern>` | Send a test SMS |
| `/reset` | Clear config for this chat |

---

## 🔥 Firebase Schema Used

Same as your existing panel:

**Read** (to verify device):
```
clients/{deviceId}                 → device info, model, status
```

**Write** (to send SMS):
```
clients/{deviceId}/webhookEvent/sendSms
{
  "from": 0,                        # SIM index (0 or 1)
  "to": "+919876543210",
  "message": "...",
  "isSended": false
}
```

Your Money System APK already listens to this path, so **no APK changes needed**.

---

## 📁 Files

```
tg-control-bot/
├── main.py             # Full bot logic
├── requirements.txt    # Python deps
├── Procfile            # Railway worker config
├── railway.json        # Railway settings
├── runtime.txt         # Python version
└── README.md
```

---

## 🆘 Troubleshooting

**Bot doesn't respond:**
- Check Railway logs - is bot running?
- Verify `BOT_TOKEN` env var

**`/list` shows nothing or errors:**
- Wrong Firebase URL → use `/firebase` to fix
- Wrong/missing auth key → use `/key` with your panel's Database Secret
- Database rules block read → make sure `clients` is readable by the auth key

**SMS sends but doesn't arrive:**
- Device offline? Check `/list` for status
- Wrong device key? Use exact key from `/list`
- Wrong SIM? Try `/sim 2`

**Pattern not matching:**
- Number must be 10-15 digits, optional `+`
- Separator: ` | ` (with spaces) or `To:`/`Message:` keywords

---

## 💡 Tips

- Use `OWNER_ID` env var to lock the bot to only you
- One bot can serve unlimited chats with different devices
- Config persists across redeploys (saved in `/tmp` - works for hours, set persistent volume for forever)
- For permanent storage on Railway, mount a volume at `/data` and set `CONFIG_FILE=/data/config.json`

---

## ✅ Done!

That's it. Set up bot → set up channel → forward messages → SMS goes out.

No web panel popup issues, no browser tabs, no manual clicks. **Pure Telegram.** 🚀
