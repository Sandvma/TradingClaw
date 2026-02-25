import os
import asyncio
from telethon import TelegramClient
import qrcode

API_ID = int(os.environ.get('TG_API_ID', ''))
API_HASH = os.environ.get('TG_API_HASH', '')

if not API_ID or not API_HASH:
    raise SystemExit('Missing TG_API_ID / TG_API_HASH')

session_name = os.environ.get('TG_SESSION', 'sandro_telegram')
qr_path = os.environ.get('TG_QR_PATH', 'telegram_qr.png')

# How long to keep trying (seconds)
TOTAL_WAIT = int(os.environ.get('TG_QR_TOTAL_WAIT', '600'))  # 10 min
# How long a single QR attempt waits before regenerating
STEP_WAIT = int(os.environ.get('TG_QR_STEP_WAIT', '90'))

client = TelegramClient(session_name, API_ID, API_HASH)

async def save_qr(url: str):
    img = qrcode.make(url)
    img.save(qr_path)
    print('✅ QR saved to:', os.path.abspath(qr_path))

async def main():
    await client.connect()

    if await client.is_user_authorized():
        me = await client.get_me()
        print(f'✅ Already authorized as: {me.id} | @{me.username}')
        return

    print('Scan this QR from Telegram Mobile/Desktop:')
    print('- Telegram mobile: Settings → Devices → Scan QR')
    print('- Telegram Desktop: Settings → Devices → Link Desktop Device')

    elapsed = 0
    qr_login = None
    while elapsed < TOTAL_WAIT:
        qr_login = await client.qr_login()
        await save_qr(qr_login.url)
        print(f'Waiting for scan/confirm... (QR refresh every ~{STEP_WAIT}s; total {TOTAL_WAIT}s)')

        try:
            await qr_login.wait(timeout=STEP_WAIT)
            break
        except asyncio.TimeoutError:
            elapsed += STEP_WAIT
            print('↻ QR expired / not scanned yet — generating a fresh one...')
            continue

    if not await client.is_user_authorized():
        print('⏱️ Timed out. Re-run to generate a new QR.')
        return

    me = await client.get_me()
    print(f'🎉 Logged in as: {me.id} | @{me.username} | {me.first_name}')

asyncio.run(main())
