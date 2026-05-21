import os
import time
from pathlib import Path
from dotenv import load_dotenv
from groq import Groq
from elevenlabs.client import ElevenLabs
from elevenlabs import save
from playwright.async_api import async_playwright
import asyncio
from moviepy.editor import AudioFileClip, ImageClip, CompositeVideoClip
import numpy as np

load_dotenv()

groq_client = Groq(api_key=os.getenv("GROQ_API_KEY"))
eleven_client = ElevenLabs(api_key=os.getenv("ELEVENLABS_API_KEY"))

def generate_script(briefing_text):
    print("📝 Writing video script...")
    response = groq_client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[{
            "role": "user",
            "content": f"""Turn this AI briefing into a natural, engaging spoken script for a 2-3 minute video.

Rules:
- Write like a smart, enthusiastic friend explaining AI news
- No markdown, no bullet points, just natural flowing speech
- Start with a warm greeting and today's date
- Group related stories together naturally
- End with a sign off like "That's your AI briefing for today, see you tomorrow!"
- Keep it conversational, punchy and interesting
- Maximum 400 words

Briefing:
{briefing_text}"""
        }]
    )
    return response.choices[0].message.content

def generate_audio(script):
    print("🎙️ Generating voice with ElevenLabs...")
    audio = eleven_client.text_to_speech.convert(
        text=script,
        voice_id="21m00Tcm4TlvDq8ikWAM",  # Rachel voice ID
        model_id="eleven_multilingual_v2"
    )
    with open("briefing_audio.mp3", "wb") as f:
        for chunk in audio:
            f.write(chunk)
    print("✅ Audio saved to briefing_audio.mp3")

async def screenshot_dashboard():
    print("📸 Taking dashboard screenshot...")
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page(viewport={"width": 1200, "height": 900})
        await page.goto(f"file://{os.path.abspath('briefing.html')}")
        await page.wait_for_timeout(2000)
        full_height = await page.evaluate("document.body.scrollHeight")
        await page.set_viewport_size({"width": 1200, "height": full_height})
        await page.wait_for_timeout(500)
        await page.screenshot(path="dashboard_full.png", full_page=True)
        await browser.close()
    print("✅ Screenshot saved")

def create_video():
    print("🎬 Creating video...")
    audio_clip = AudioFileClip("briefing_audio.mp3")
    audio_duration = audio_clip.duration

    img_clip = ImageClip("dashboard_full.png")
    img_width, img_height = img_clip.size
    video_height = 900
    video_width = 1200

    # How far to scroll
    scroll_distance = max(0, img_height - video_height)

    def make_frame(t):
        # Slow scroll effect
        progress = min(t / (audio_duration * 0.85), 1.0)
        y_offset = int(progress * scroll_distance)
        frame = np.array(img_clip.get_frame(0))
        cropped = frame[y_offset:y_offset + video_height, 0:video_width]
        return cropped

    from moviepy.editor import VideoClip
    video = VideoClip(make_frame, duration=audio_duration)
    video = video.set_audio(audio_clip)

    output_file = "daily_briefing.mp4"
    video.write_videofile(
        output_file,
        fps=24,
        codec="libx264",
        audio_codec="aac",
        logger=None
    )
    print(f"✅ Video saved to {output_file}")
    os.system(f"open {output_file}")

async def main(briefing_text):
    script = generate_script(briefing_text)
    print("\n--- SCRIPT PREVIEW ---")
    print(script[:300] + "...")
    print("----------------------\n")
    
    generate_audio(script)
    await screenshot_dashboard()
    create_video()

def make_video(briefing_text):
    asyncio.run(main(briefing_text))