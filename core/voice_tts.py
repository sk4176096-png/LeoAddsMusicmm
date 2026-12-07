import logging
import os
import subprocess
import config

logger = logging.getLogger("LeoMultiIDManager")

VOICE_FILE = os.path.join("assets", "vc_girl_hello.mp3")
RAW_TTS_FILE = os.path.join("assets", "raw_tts.mp3")


async def ensure_vc_greeting_audio() -> str:
    """
    Generates a natural Indian female voice audio saying 'Hello, aap kaise ho?'
    with a brief 1-second silence lead-in so everyone in VC hears it clearly.
    """
    os.makedirs("assets", exist_ok=True)
    if os.path.exists(VOICE_FILE) and os.path.getsize(VOICE_FILE) > 1000:
        return VOICE_FILE

    text = getattr(config, "VC_GREETING_TEXT", "Hello, aap kaise ho?").strip() or "Hello, aap kaise ho?"
    generated = False

    # 1. Try Microsoft Edge Neural Indian Female Voice (hi-IN-SwaraNeural)
    try:
        import edge_tts
        communicate = edge_tts.Communicate(text, voice="hi-IN-SwaraNeural", rate="-5%", pitch="+5Hz")
        await communicate.save(RAW_TTS_FILE)
        if os.path.exists(RAW_TTS_FILE) and os.path.getsize(RAW_TTS_FILE) > 500:
            generated = True
            logger.info("Generated female VC greeting via edge-tts (SwaraNeural).")
    except Exception as e:
        logger.warning(f"edge-tts failed, falling back to gTTS: {e}")

    # 2. Fallback to Google TTS Hindi Female Voice
    if not generated:
        try:
            from gtts import gTTS
            tts = gTTS(text=text, lang="hi", tld="co.in", slow=False)
            tts.save(RAW_TTS_FILE)
            if os.path.exists(RAW_TTS_FILE) and os.path.getsize(RAW_TTS_FILE) > 500:
                generated = True
                logger.info("Generated female VC greeting via gTTS.")
        except Exception as e:
            logger.error(f"gTTS also failed: {e}")

    # 3. Add 1.2s silence before voice so VC connection stabilizes before speaking
    if generated:
        try:
            cmd = [
                "ffmpeg", "-y",
                "-f", "lavfi", "-t", "1.2", "-i", "anullsrc=r=48000:cl=stereo",
                "-i", RAW_TTS_FILE,
                "-filter_complex", "[0:a][1:a]concat=n=2:v=0:a=1[out]",
                "-map", "[out]",
                "-ac", "2", "-ar", "48000", "-b:a", "128k",
                VOICE_FILE,
            ]
            subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if os.path.exists(VOICE_FILE) and os.path.getsize(VOICE_FILE) > 1000:
                return VOICE_FILE
        except Exception as e:
            logger.warning(f"ffmpeg padding skipped, using raw TTS file: {e}")
            return RAW_TTS_FILE

    # 4. Ultimate silent fallback if no internet during generation
    subprocess.run(
        [
            "ffmpeg", "-y", "-f", "lavfi", "-t", "3",
            "-i", "anullsrc=r=48000:cl=stereo", "-b:a", "64k", VOICE_FILE
        ],
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return VOICE_FILE
