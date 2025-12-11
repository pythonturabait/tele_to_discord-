#!/usr/bin/env python3
# tele_to_discord.py
import os
import asyncio
import logging
import aiohttp
from telethon import TelegramClient, events
from dotenv import load_dotenv

load_dotenv()

API_ID = int(os.getenv("API_ID") or 0)
API_HASH = os.getenv("API_HASH")
DISCORD_WEBHOOK = os.getenv("DISCORD_WEBHOOK")
TARGET_CHAT = os.getenv("TARGET_CHAT") or None
# Ścieżka do pliku sesji - domyślnie zapisujemy na /data (persistent disk na Render)
SESSION_PATH = os.getenv("SESSION_PATH") or "userbot_session"
TMP_DIR = "tmp_media"

os.makedirs(TMP_DIR, exist_ok=True)
os.makedirs(os.path.dirname(SESSION_PATH) or ".", exist_ok=True)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

if not API_ID or not API_HASH or not DISCORD_WEBHOOK:
    logging.error("Uzupełnij API_ID, API_HASH i DISCORD_WEBHOOK w zmiennych środowiskowych.")
    raise SystemExit(1)

client = TelegramClient(SESSION_PATH, API_ID, API_HASH)

async def send_to_discord(content: str = None, file_path: str = None, filename: str = None):
    async with aiohttp.ClientSession() as session:
        try:
            if file_path and os.path.exists(file_path):
                with open(file_path, "rb") as f:
                    form = aiohttp.FormData()
                    form.add_field("file", f, filename=filename or os.path.basename(file_path))
                    form.add_field("content", content or "")
                    async with session.post(DISCORD_WEBHOOK, data=form) as resp:
                        text = await resp.text()
                        if resp.status >= 400:
                            logging.error("Błąd Discord %s: %s", resp.status, text)
                        else:
                            logging.info("Wysłano do Discord (plik).")
            else:
                payload = {"content": content or ""}
                async with session.post(DISCORD_WEBHOOK, json=payload) as resp:
                    text = await resp.text()
                    if resp.status >= 400:
                        logging.error("Błąd Discord %s: %s", resp.status, text)
                    else:
                        logging.info("Wysłano do Discord (tekst).")
        except Exception as e:
            logging.exception("Wyjątek przy wysyłaniu do Discord: %s", e)

@client.on(events.NewMessage())
async def handler(event):
    try:
        chat = await event.get_chat()
        chat_identifier = getattr(chat, "username", None) or getattr(chat, "id", None) or event.chat_id
        # jeśli ustawiono TARGET_CHAT — filtrowanie
        if TARGET_CHAT:
            if str(TARGET_CHAT).lower() not in str(chat_identifier).lower() and str(TARGET_CHAT) != str(event.chat_id):
                return
        sender = await event.get_sender()
        sender_name = getattr(sender, "username", None) or getattr(sender, "first_name", None) or str(getattr(sender, "id", "unknown"))
        time_str = event.message.date.isoformat()
        header = f"[{chat_identifier}] [{sender_name}] {time_str}"
        text = event.raw_text or ""
        full_text = (header + " — " + text) if text else header
        logging.info("Odebrano: %s", full_text[:300])
        if event.message.media:
            try:
                path = await client.download_media(event.message, file=f"{TMP_DIR}/msg_{event.message.id}")
                logging.info("Pobrano media: %s", path)
                await send_to_discord(content=full_text, file_path=path, filename=os.path.basename(path))
                try:
                    os.remove(path)
                except Exception:
                    pass
                return
            except Exception as e:
                logging.exception("Błąd pobierania media: %s", e)
        await send_to_discord(content=full_text)
    except Exception as e:
        logging.exception("Błąd w handlerze: %s", e)

async def main():
    logging.info("Uruchamiam klienta Telethon...")
    await client.start()
    me = await client.get_me()
    logging.info("Zalogowano jako %s (%s)", getattr(me, "username", None), getattr(me, "id", None))
    if not TARGET_CHAT:
        logging.info("Brak TARGET_CHAT — skrypt będzie logował wiadomości ze wszystkich czatów, z których jest członkiem.")
    await client.run_until_disconnected()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logging.info("Zamykam...")
