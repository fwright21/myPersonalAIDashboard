"""
Recover messages sent to the AI Briefing bot since March 19 and save them to the database.
Run this once interactively — it will ask for your phone number and a Telegram verification code.
"""
import asyncio
from datetime import datetime, timezone
from telethon import TelegramClient
from telethon.tl.types import MessageEntityUrl, MessageEntityTextUrl
from database import init_db, save_telegram_post

API_ID = 35768172
API_HASH = "aac8998e028d4b8124a9aae2160438ff"
BOT_USERNAME = "aibriefingbot"  # will search by bot token owner
SINCE = datetime(2026, 3, 19, tzinfo=timezone.utc)


async def recover():
    init_db()
    client = TelegramClient("recover_session", API_ID, API_HASH)
    await client.start()

    print("\nSearching for your AI Briefing bot chat...")

    # Find the bot chat
    bot_entity = None
    async for dialog in client.iter_dialogs():
        if dialog.is_user and dialog.entity.bot:
            name = getattr(dialog.entity, "username", "") or ""
            fname = getattr(dialog.entity, "first_name", "") or ""
            if "briefing" in name.lower() or "briefing" in fname.lower():
                bot_entity = dialog.entity
                print(f"Found bot: {fname} (@{name})")
                break

    if not bot_entity:
        print("Couldn't auto-find the bot. Listing all bot chats:")
        async for dialog in client.iter_dialogs():
            if dialog.is_user and dialog.entity.bot:
                print(f"  - {dialog.entity.first_name} (@{getattr(dialog.entity, 'username', '')})")
        username = input("Enter the bot username from the list above: ").strip().lstrip("@")
        bot_entity = await client.get_entity(username)

    print(f"\nFetching your messages to the bot since {SINCE.date()}...")

    saved = 0
    skipped = 0

    async for message in client.iter_messages(bot_entity, from_user="me"):
        if message.date < SINCE:
            break

        text = message.text or ""
        if not text.strip():
            skipped += 1
            continue

        # Extract URL from entities if present
        url = None
        if message.entities:
            for ent in message.entities:
                if isinstance(ent, (MessageEntityUrl, MessageEntityTextUrl)):
                    if isinstance(ent, MessageEntityUrl):
                        url = text[ent.offset:ent.offset + ent.length]
                    else:
                        url = ent.url
                    break

        # Build content the same way the bot does
        if url:
            content = f"{text}\n\nOriginal link:\n{url}\n"
        else:
            content = text

        save_telegram_post(content, url)
        date_str = message.date.strftime("%Y-%m-%d %H:%M")
        print(f"  ✅ Saved [{date_str}]: {text[:60]}...")
        saved += 1

    print(f"\nDone! Saved {saved} messages, skipped {skipped} empty ones.")
    await client.disconnect()


if __name__ == "__main__":
    asyncio.run(recover())
