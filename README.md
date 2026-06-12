# Telegram Bot Server - Railway Deployment

## Quick Deploy to Railway

### Step 1: Push to GitHub

```bash
cd telegram-server
git init
git add .
git commit -m "Initial commit"
git remote add origin YOUR_GITHUB_REPO
git push -u origin main
```

### Step 2: Deploy on Railway

1. Go to https://railway.app
2. Click "New Project"
3. Select "Deploy from GitHub repo"
4. Choose your `telegram-server` repo
5. Click "Deploy"

### Step 3: Add Environment Variables

In Railway dashboard, go to Variables and add:

**FIREBASE_DB_URL**
```
https://your-project.firebaseio.com
```

**FIREBASE_CONFIG** (JSON format)
```json
{
  "type": "service_account",
  "project_id": "your-project-id",
  "private_key_id": "xxxxx",
  "private_key": "-----BEGIN PRIVATE KEY-----\nYOUR_KEY\n-----END PRIVATE KEY-----\n",
  "client_email": "firebase-adminsdk@your-project.iam.gserviceaccount.com",
  "client_id": "xxxxx",
  "auth_uri": "https://accounts.google.com/o/oauth2/auth",
  "token_uri": "https://oauth2.googleapis.com/token",
  "auth_provider_x509_cert_url": "https://www.googleapis.com/oauth2/v1/certs",
  "client_x509_cert_url": "https://www.googleapis.com/robot/v1/metadata/x509/firebase-adminsdk%40your-project.iam.gserviceaccount.com"
}
```

### How to Get Firebase Config:

1. Go to Firebase Console
2. Project Settings → Service Accounts
3. Click "Generate new private key"
4. Download JSON file
5. Copy entire JSON content to `FIREBASE_CONFIG`

### Step 4: Save & Deploy

Railway will automatically:
- Install dependencies
- Start the bot server
- Monitor all devices
- Auto-restart on failure

## How It Works

1. Server monitors Firebase `/devices` path
2. For each device with `telegramEnabled: true`, starts a bot
3. Bot listens to specified Telegram channel
4. Extracts number & message from bot messages
5. Sends to Firebase → Device reads → Sends SMS

## Message Format

Bot accepts:

**Format 1:**
```
+919876543210 | Hello world
```

**Format 2:**
```
To: +919876543210
Message: Hello world
```

## Logs

View logs in Railway dashboard:
- Real-time bot status
- Message processing
- Errors and debugging

## Cost

Railway offers:
- $5 free credit/month
- Pay-as-you-go after that
- ~$0.50-1/month for this service

## Monitoring

Server logs:
- 💓 Heartbeat every 30 seconds
- 🚀 Bot start notifications  
- 📤 SMS send confirmations
- ❌ Error alerts

## Stop/Restart

In Railway dashboard:
- Click "..." → "Restart"
- Or push new code to GitHub (auto-deploys)

## Alternative: Heroku

```bash
heroku create your-app-name
heroku config:set FIREBASE_DB_URL="https://..."
heroku config:set FIREBASE_CONFIG='{"type":"service_account",...}'
git push heroku main
```

## Alternative: VPS

```bash
cd telegram-server
pip install -r requirements.txt

# Set environment
export FIREBASE_DB_URL="https://..."
export FIREBASE_CONFIG='{"type":"service_account",...}'

# Run
python main.py
```

Done! 🚀
