"""
Telegram Bot Server for Railway Deployment
Multi-device SMS relay via Telegram
"""

import os
import asyncio
import logging
import re
import time
from telegram import Update
from telegram.ext import ApplicationBuilder, MessageHandler, filters
import firebase_admin
from firebase_admin import credentials, db
import json

# Logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(message)s')
logger = logging.getLogger(__name__)

# Firebase config from environment
FIREBASE_CONFIG = json.loads(os.environ.get('FIREBASE_CONFIG', '{}'))
FIREBASE_DB_URL = os.environ.get('FIREBASE_DB_URL', '')

# Initialize Firebase
if FIREBASE_CONFIG:
    cred = credentials.Certificate(FIREBASE_CONFIG)
    firebase_admin.initialize_app(cred, {'databaseURL': FIREBASE_DB_URL})
    logger.info("✅ Firebase initialized")
else:
    logger.error("❌ Firebase config missing!")

# Patterns
pattern_simple = re.compile(r"(\+?\d{10,15})\s*\|\s*(.*)")
pattern_rich = re.compile(r"To:\s*(\+?\d{10,15}).*?Message:\s*(.*)", re.DOTALL)

# Active bots
active_bots = {}
last_sent = {}

async def create_handler(device_id, chat_id, sim_index, start_time):
    """Create message handler for device"""
    
    async def handler(update: Update, context):
        try:
            msg = update.effective_message
            if not msg or not msg.text:
                return
            
            # Ignore old messages
            if msg.date.timestamp() < start_time:
                return
            
            # Check channel
            if update.effective_chat.id != int(chat_id):
                return
            
            text = msg.text.strip()
            
            # Pattern match
            match = pattern_simple.search(text)
            if not match:
                match = pattern_rich.search(text)
            
            if not match:
                return
            
            to_number = match.group(1).replace(" ", "")
            sms_body = match.group(2).strip().replace("\n", " ")
            
            # Duplicate check
            key = f"{device_id}-{to_number}-{sms_body}"
            if key in last_sent.get(device_id, set()):
                return
            
            if device_id not in last_sent:
                last_sent[device_id] = set()
            last_sent[device_id].add(key)
            
            logger.info(f"📤 [{device_id}] {to_number} → {sms_body[:40]}")
            
            # Send to Firebase
            ref = db.reference(f'devices/{device_id}/webhookEvent/sendSms')
            ref.set({
                'from': sim_index,
                'to': to_number,
                'message': sms_body,
                'isSended': False,
                'timestamp': int(time.time() * 1000)
            })
            
            # Update device
            device_ref = db.reference(f'devices/{device_id}')
            device_ref.update({
                'lastTelegramMessage': f"{to_number}: {sms_body[:50]}",
                'lastMessageTime': int(time.time() * 1000)
            })
            
            logger.info(f"✅ [{device_id}] Sent")
            
        except Exception as e:
            logger.error(f"❌ [{device_id}] Error: {e}")
    
    return handler

async def start_bot(device_id, config):
    """Start bot for device"""
    try:
        bot_token = config.get('botToken')
        chat_id = config.get('chatId')
        sim_index = config.get('simIndex', 0)
        
        if not bot_token or not chat_id:
            return
        
        logger.info(f"🚀 Starting bot: {device_id}")
        
        app = ApplicationBuilder().token(bot_token).build()
        start_time = int(time.time())
        
        handler = await create_handler(device_id, chat_id, sim_index, start_time)
        app.add_handler(MessageHandler(filters.TEXT & (~filters.COMMAND), handler))
        
        active_bots[device_id] = app
        
        await app.initialize()
        await app.start()
        await app.updater.start_polling(drop_pending_updates=True)
        
        logger.info(f"✅ Bot active: {device_id}")
        
    except Exception as e:
        logger.error(f"❌ Failed {device_id}: {e}")

async def sync_bots():
    """Sync with Firebase"""
    try:
        devices_ref = db.reference('devices')
        devices = devices_ref.get() or {}
        
        # Stop disabled
        for device_id in list(active_bots.keys()):
            if device_id not in devices or not devices[device_id].get('telegramEnabled'):
                logger.info(f"🛑 Stopping: {device_id}")
                app = active_bots[device_id]
                await app.stop()
                await app.shutdown()
                del active_bots[device_id]
        
        # Start new
        for device_id, config in devices.items():
            if config.get('telegramEnabled') and device_id not in active_bots:
                await start_bot(device_id, config)
        
    except Exception as e:
        logger.error(f"❌ Sync error: {e}")

async def monitor():
    """Main monitoring loop"""
    logger.info("👀 Monitoring devices...")
    
    def on_change(event):
        asyncio.create_task(sync_bots())
    
    devices_ref = db.reference('devices')
    devices_ref.listen(on_change)
    
    await sync_bots()
    
    # Keep alive
    while True:
        await asyncio.sleep(30)
        logger.info(f"💓 Active bots: {len(active_bots)}")

if __name__ == "__main__":
    logger.info("🤖 Telegram Bot Server Starting...")
    asyncio.run(monitor())
