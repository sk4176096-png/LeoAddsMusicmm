import asyncio
import logging
import random
import time
from collections import deque
from typing import Deque, Dict, List
import httpx
from pyrogram import Client, filters
from pyrogram.enums import ChatAction, ChatType
from pyrogram.types import Message
import config
from core.accounts import db

logger = logging.getLogger("LeoMultiIDManager")

# Track last reply timestamp per (assistant_user_id, chat_id) to avoid spam
LAST_REPLY_AT: Dict[tuple, float] = {}

# Keep recent 12 messages per group so AI understands ongoing conversation context
GROUP_MEMORY: Dict[int, Deque[str]] = {}

# Track last fallback reply per chat so it never repeats the same line back-to-back
LAST_FALLBACK: Dict[int, str] = {}

FALLBACK_REPLIES = [
    "haan bhai sahi bol raha hai",
    "arre wah, aur sunao kya chal raha",
    "accha aisa kya, mast hai yaar",
    "haha sahi hai bilkul",
    "aur batao kya scene hai aaj?",
    "hmm samajh gaya bhai",
    "kya baat hai, badhiya!",
    "achha ji, phir kya hua?",
    "ekdam sahi bola yaar",
    "haan haan bilkul",
]


def _get_clean_groq_key() -> str:
    key = getattr(config, "GROQ_API_KEY", "").strip()
    if key.startswith("Gsk_"):
        key = "gsk_" + key[4:]
    return key


def _get_clean_gemini_key() -> str:
    return getattr(config, "GEMINI_API_KEY", "").strip()


def _build_system_prompt(bot_name: str, group_title: str) -> str:
    persona = getattr(
        config,
        "AI_PERSONA",
        "Tum ek normal, friendly Indian dost ho jo Telegram group mein casual Hinglish mein baat karta hai.",
    )
    return (
        f"Tumhara naam '{bot_name}' hai aur tum '{group_title}' Telegram group ke ek normal human member ho. "
        f"{persona}\n\n"
        "STRICT RULES (Inhe kabhi mat todna):\n"
        "1. Ekdam real insaan ki tarah chhote, natural aur casual replies do (sirf 1 se 2 chhoti lines, max 15-20 words).\n"
        "2. Hamesha Hinglish (Roman Hindi + English mix) mein baat karo jaise normal Indian dost Telegram par chat karte hain (jaise: 'haan bhai', 'kya scene hai', 'sahi hai yaar', 'mast', 'arre').\n"
        "3. Kabhi bhi yeh mat bolna ki tum AI, bot, assistant ya language model ho. Agar koi pooche 'bot ho kya?' toh mazak mein bolo 'nahi bhai insaan hi hoon, kya hua?'.\n"
        "4. Formal greeting, bullet points, ya 'Main aapki kaise madad kar sakta hoon' jaise robotic sentences bilkul mat likhna.\n"
        "5. Har message mein emoji mat bharo, kabhi-kabhi 1 natural emoji use kar sakte ho."
    )


async def fetch_gemini_reply(prompt_text: str, system_prompt: str, api_key: str) -> str:
    models = ["gemini-2.5-flash", "gemini-2.0-flash"]
    last_err = None
    async with httpx.AsyncClient(timeout=12.0) as client:
        for model in models:
            try:
                url = (
                    f"https://generativelanguage.googleapis.com/v1beta/models/"
                    f"{model}:generateContent?key={api_key}"
                )
                payload = {
                    "systemInstruction": {"parts": [{"text": system_prompt}]},
                    "contents": [{"role": "user", "parts": [{"text": prompt_text}]}],
                    "generationConfig": {
                        "temperature": 0.9,
                        "maxOutputTokens": 90,
                    },
                }
                resp = await client.post(url, json=payload)
                resp.raise_for_status()
                data = resp.json()
                candidates = data.get("candidates", [])
                if candidates:
                    parts = candidates[0].get("content", {}).get("parts", [])
                    if parts and parts[0].get("text"):
                        return parts[0]["text"].strip()
            except Exception as e:
                last_err = e
                continue
    if last_err:
        raise last_err
    return ""


async def fetch_groq_reply(prompt_text: str, system_prompt: str, api_key: str) -> str:
    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": "llama-3.3-70b-versatile",
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt_text},
        ],
        "temperature": 0.9,
        "max_tokens": 90,
    }
    async with httpx.AsyncClient(timeout=12.0) as client:
        resp = await client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()
        choices = data.get("choices", [])
        if choices:
            return choices[0].get("message", {}).get("content", "").strip()
    return ""


async def generate_human_ai_reply(
    history: List[str],
    sender_name: str,
    user_text: str,
    bot_name: str,
    group_title: str,
    replied_context: str = "",
    chat_id: int = 0,
) -> str:
    system_prompt = _build_system_prompt(bot_name, group_title)
    recent_chat = "\n".join(history[-8:])
    reply_note = f"(Is message par reply kiya gaya hai: '{replied_context}')\n" if replied_context else ""
    prompt_text = (
        f"Group ki recent chat:\n{recent_chat}\n\n"
        f"{reply_note}"
        f"Ab {sender_name} ne likha: \"{user_text}\"\n"
        f"{bot_name} bankar ek natural chhota reply likho:"
    )

    groq_key = _get_clean_groq_key()
    gemini_key = _get_clean_gemini_key()

    # 1. Try Groq first if available (super fast & free tier friendly)
    if groq_key:
        try:
            ans = await fetch_groq_reply(prompt_text, system_prompt, groq_key)
            if ans:
                return ans
        except Exception as e:
            logger.error(f"Groq API error: {e}")

    # 2. Try Gemini if available
    if gemini_key:
        try:
            ans = await fetch_gemini_reply(prompt_text, system_prompt, gemini_key)
            if ans:
                return ans
        except Exception as e:
            logger.error(f"Gemini API error: {e}")

    # 3. Smart non-repeating fallback if both APIs fail or no key is set
    last = LAST_FALLBACK.get(chat_id, "")
    choices = [r for r in FALLBACK_REPLIES if r != last]
    chosen = random.choice(choices) if choices else random.choice(FALLBACK_REPLIES)
    LAST_FALLBACK[chat_id] = chosen
    return chosen


def attach_assistant_handlers(client: Client, assistant_id: int, assistant_name: str) -> None:
    """
    Attaches auto group-discovery and realistic human-like AI group chat handlers.
    """

    @client.on_message(filters.group & ~filters.me, group=10)
    async def auto_group_sync_and_chat(_, message: Message):
        chat = message.chat
        if not chat or chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
            return

        # 1. Automatically save/register this group ID in DB
        title = chat.title or f"Group {chat.id}"
        await db.allow_group(chat.id, title)

        if not message.text or message.text.startswith("/"):
            return

        sender_name = (
            message.from_user.first_name
            if message.from_user and message.from_user.first_name
            else "Member"
        )

        # Save message in short-term group context memory
        mem = GROUP_MEMORY.setdefault(chat.id, deque(maxlen=12))
        mem.append(f"{sender_name}: {message.text}")

        # 2. Check if Auto-Chat is enabled
        if not await db.get_auto_chat():
            return

        is_replied_to_me = bool(
            message.reply_to_message
            and message.reply_to_message.from_user
            and message.reply_to_message.from_user.id == assistant_id
        )
        is_mentioned = assistant_name.lower() in message.text.lower()

        # Always reply when directly replied/mentioned; otherwise 40% natural participation
        if not (is_replied_to_me or is_mentioned or random.random() < 0.40):
            return

        now = time.time()
        key = (assistant_id, chat.id)
        if not is_replied_to_me and (now - LAST_REPLY_AT.get(key, 0.0) < config.CHAT_COOLDOWN):
            return

        LAST_REPLY_AT[key] = now

        replied_context = ""
        if message.reply_to_message and message.reply_to_message.text:
            replied_context = message.reply_to_message.text[:120]

        reply_text = await generate_human_ai_reply(
            history=list(mem),
            sender_name=sender_name,
            user_text=message.text,
            bot_name=assistant_name,
            group_title=title,
            replied_context=replied_context,
            chat_id=chat.id,
        )

        # Clean accidental quotes or name prefixes
        reply_text = reply_text.strip().strip('"').strip("'")
        if reply_text.lower().startswith(f"{assistant_name.lower()}:"):
            reply_text = reply_text.split(":", 1)[1].strip()

        try:
            await client.send_chat_action(chat.id, ChatAction.TYPING)
            typing_delay = min(4.0, max(1.2, len(reply_text) * 0.05))
            await asyncio.sleep(typing_delay)
            await message.reply_text(reply_text)
            mem.append(f"{assistant_name}: {reply_text}")
        except Exception as e:
            logger.debug(f"Auto-chat skipped in {chat.id}: {e}")
