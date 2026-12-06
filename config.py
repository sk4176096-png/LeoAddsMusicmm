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

# Auto-Chat default state (true/false) and cooldown per group (seconds)
AUTO_CHAT_DEFAULT = os.getenv("AUTO_CHAT", "true").lower() == "true"
CHAT_COOLDOWN = float(os.getenv("CHAT_COOLDOWN", "8.0"))
