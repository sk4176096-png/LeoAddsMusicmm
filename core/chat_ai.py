import asyncio
import logging
import random
import time
from typing import Dict
from pyrogram import Client, filters
from pyrogram.enums import ChatAction, ChatType
from pyrogram.types import Message
import config
from core.accounts import db

logger = logging.getLogger("LeoMultiIDManager")

# Track last reply timestamp per (assistant_user_id, chat_id) to avoid spam
LAST_REPLY_AT: Dict[tuple, float] = {}

GREETINGS = [
    "Hey! Kaise ho aap?",
    "Hello ji, sab badhiya?",
    "Hi! Kya haal chal hain?",
    "Namaste! Bataiye kya chal raha hai group mein?",
]

HOW_ARE_YOU = [
    "Main ekdam mast hoon, aap sunao kaise ho?",
    "Sab badhiya chal raha hai, aap batao!",
    "Ekdam first class! Aap kaise hain?",
]

VC_REPLIES = [
    "VC on karo, abhi join karte hain!",
    "Aao VC mein baatein karte hain.",
    "Main VC mein ready hoon, chalo!",
]

GENERAL_REPLIES = [
    "Haan bilkul sahi kaha aapne!",
    "Accha ji, aur batao kya chal raha hai?",
    "Sahi baat hai, full support!",
    "Haha nice! Aur sab kaise hain yahan?",
    "Hmm samajh gaya, interesting!",
    "Kya baat hai, group mein aaj full raunak hai!",
]


def generate_natural_reply(text: str, bot_name: str) -> str:
    msg = text.lower().strip()
    if any(w in msg for w in ["hi", "hello", "hey", "hlo", "namaste", "salam"]):
        return random.choice(GREETINGS)
    if any(w in msg for w in ["kaise ho", "kya haal", "how are you", "kaisa hai", "sab thik"]):
        return random.choice(HOW_ARE_YOU)
    if any(w in msg for w in ["vc", "voice chat", "call", "gaana", "song", "music"]):
        return random.choice(VC_REPLIES)
    if any(w in msg for w in ["naam", "kaun", "who are you", "intro"]):
        return f"Mera naam {bot_name} hai, main is group ka assistant hoon!"
    if "?" in msg:
        return random.choice([
            "Haan bilkul, kyun nahi!",
            "Mujhe bhi yahi lagta hai.",
            "Thoda aur detail mein batao na!",
        ])
    return random.choice(GENERAL_REPLIES)


def attach_assistant_handlers(client: Client, assistant_id: int, assistant_name: str) -> None:
    """
    Attaches auto group-discovery and natural group chat handlers to an assistant userbot.
    """

    @client.on_message(filters.group & ~filters.me, group=10)
    async def auto_group_sync_and_chat(_, message: Message):
        chat = message.chat
        if not chat or chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
            return

        # 1. Automatically save/register this group ID in DB
        title = chat.title or f"Group {chat.id}"
        await db.allow_group(chat.id, title)

        # 2. Check if Auto-Chat is enabled
        if not await db.get_auto_chat():
            return

        if not message.text or message.text.startswith("/"):
            return

        # Reply if mentioned, replied-to, or randomly (35% chance) to keep chat natural
        is_replied_to_me = bool(
            message.reply_to_message
            and message.reply_to_message.from_user
            and message.reply_to_message.from_user.id == assistant_id
        )
        is_mentioned = assistant_name.lower() in message.text.lower()

        if not (is_replied_to_me or is_mentioned or random.random() < 0.35):
            return

        now = time.time()
        key = (assistant_id, chat.id)
        if not is_replied_to_me and (now - LAST_REPLY_AT.get(key, 0.0) < config.CHAT_COOLDOWN):
            return

        LAST_REPLY_AT[key] = now
        reply_text = generate_natural_reply(message.text, assistant_name)

        try:
            await client.send_chat_action(chat.id, ChatAction.TYPING)
            await asyncio.sleep(random.uniform(1.2, 2.5))
            await message.reply_text(reply_text)
        except Exception as e:
            logger.debug(f"Auto-chat skipped in {chat.id}: {e}")
