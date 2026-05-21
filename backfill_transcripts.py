import os
from database import get_todays_saves, save_telegram_post
from telegram_bot import download_audio, transcribe_audio

print("🔎 Looking for reels without transcripts...")

saves = get_todays_saves()

for save in saves:

    if not save.url:
        continue

    if "instagram.com" not in save.url:
        continue

    # Skip ones already processed
    if "INSTAGRAM REEL TRANSCRIPT" in save.content:
        continue

    print("🎧 Processing:", save.url)

    audio_path = download_audio(save.url)

    if not audio_path:
        print("⚠️ Could not download audio")
        continue

    transcript = transcribe_audio(audio_path)

    if transcript:

        new_content = f"""INSTAGRAM REEL TRANSCRIPT:
{transcript}

Original link:
{save.url}
"""

        save_telegram_post(new_content, save.url)

        print("✅ Transcript added")

    else:
        print("⚠️ No transcript generated")

print("🎉 Done!")