import os
from telethon import TelegramClient

# NOTE: This script performs an interactive login and creates a local session file.
# The session file grants access to your Telegram account from this machine.

API_ID = int(os.environ.get("TG_API_ID", ""))
API_HASH = os.environ.get("TG_API_HASH", "")
PHONE = os.environ.get("TG_PHONE", "")

if not API_ID or not API_HASH or not PHONE:
    raise SystemExit("Missing TG_API_ID / TG_API_HASH / TG_PHONE environment variables")

# Store session locally in workspace (you can move/delete it anytime)
session_name = os.environ.get("TG_SESSION", "sandro_telegram")

client = TelegramClient(session_name, API_ID, API_HASH)

async def main():
    print(f"Session file will be created as: {session_name}.session")
    print("Starting Telegram login...")
    await client.start(phone=PHONE)
    me = await client.get_me()
    print(f"Logged in as: {me.id} | @{me.username} | {me.first_name or ''} {me.last_name or ''}")
    print("Done.")

with client:
    client.loop.run_until_complete(main())
