import os
from dotenv import load_dotenv

load_dotenv()

API_ID = int(os.getenv("API_ID", "0"))
API_HASH = os.getenv("API_HASH", "")
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
OWNER_ID = int(os.getenv("OWNER_ID", "0"))

# Optional: Comma-separated initial Pyrogram string sessions
INITIAL_SESSIONS = [
    s.strip() for s in os.getenv("STRING_SESSIONS", "").split(",") if s.strip()
]

# Optional MongoDB URI (falls back to local JSON storage if not provided)
MONGO_URI = os.getenv("MONGO_URI", "")

# Delay (in seconds) between group broadcasts to prevent FloodWait
BROADCAST_DELAY = float(os.getenv("BROADCAST_DELAY", "2.0"))

# Realistic AI Group Chat settings
AUTO_CHAT_DEFAULT = os.getenv("AUTO_CHAT", "true").lower() == "true"
CHAT_COOLDOWN = float(os.getenv("CHAT_COOLDOWN", "5.0"))

# AI API Keys (Set GROQ_API_KEY or GEMINI_API_KEY in Railway Variables)
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()

# Voice Chat Girl Greeting Text
VC_GREETING_TEXT = os.getenv("VC_GREETING_TEXT", "Hello, aap kaise ho?").strip()

AI_PERSONA = os.getenv(
    "AI_PERSONA",
    "Tum ek normal, friendly Indian dost ho jo Telegram group mein doston ke saath casual Hinglish (Roman Hindi + English) mein baat karta hai."
).strip()
