import asyncio
import logging
import os
import random
import time
from typing import Dict, List
import httpx
from pyrogram import Client, filters
from pyrogram.enums import ChatAction, ChatType
from pyrogram.types import Message
import config
from core.accounts import db

logger = logging.getLogger("LeoMultiIDManager")

LAST_REPLY_AT: Dict[tuple, float] = {}
LAST_GROUP_REPLY_AT: Dict[int, float] = {}
LAST_FALLBACK: Dict[int, str] = {}
LAST_AI_ERROR: str = ""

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


def get_clean_groq_key() -> str:
    raw = os.getenv("GROQ_API_KEY") or getattr(config, "GROQ_API_KEY", "") or ""
    key = raw.strip().strip('"').strip("'")
    if key.startswith("Gsk_"):
        key = "gsk_" + key[4:]
    return key


def get_clean_gemini_key() -> str:
    raw = os.getenv("GEMINI_API_KEY") or getattr(config, "GEMINI_API_KEY", "") or ""
    return raw.strip().strip('"').strip("'")


def get_ai_engine_status() -> str:
    groq_ok = bool(get_clean_groq_key())
    gemini_ok = bool(get_clean_gemini_key())
    if gemini_ok and groq_ok:
        return "Gemini 3.5 Flash-Lite + Groq Real AI"
    if gemini_ok:
        return "Gemini 3.5 Flash-Lite Real AI"
    if groq_ok:
        return "Groq Real AI"
    return "No AI Key Set!"


def _build_system_prompt(bot_name: str, group_title: str) -> str:
    persona = os.getenv("AI_PERSONA") or getattr(
        config,
        "AI_PERSONA",
        "Tum ek normal, friendly Indian dost ho jo Telegram group mein casual Hinglish mein baat karta hai.",
    )
    return (
        f"Tumhara naam '{bot_name}' hai aur tum '{group_title}' Telegram group ke ek normal human member ho. "
        f"{persona}\n\n"
        "STRICT RULES:\n"
        "1. Ekdam real insaan ki tarah chhote, natural aur casual replies do (sirf 1 se 2 chhoti lines, max 15-20 words).\n"
        "2. Hamesha Hinglish (Roman Hindi + English mix) mein baat karo jaise normal Indian dost Telegram par chat karte hain (jaise: 'haan bhai', 'kya scene hai', 'sahi hai yaar', 'mast', 'arre', 'badhiya').\n"
        "3. Kabhi bhi yeh mat bolna ki tum AI, bot, assistant ya language model ho. Agar koi pooche 'bot ho kya?' toh mazak mein bolo 'nahi bhai insaan hi hoon, kya hua?'.\n"
        "4. Formal greeting, bullet points, ya 'Main aapki kaise madad kar sakta hoon' jaise robotic sentences bilkul mat likhna.\n"
        "5. Har baar alag aur natural jawab do jo pichli chat aur user ke message se directly juda ho."
    )


async def fetch_gemini_reply(prompt_text: str, system_prompt: str, api_key: str) -> str:
    base_url = "https://generativelanguage.googleapis.com/v1beta"
    # Always try gemini-3.5-flash-lite first (confirmed active)
    models = ["models/gemini-3.5-flash-lite"]
    last_err = None
    async with httpx.AsyncClient(timeout=15.0) as client:
        try:
            list_resp = await client.get(f"{base_url}/models?key={api_key}")
            if list_resp.status_code == 200:
                for m in list_resp.json().get("models", []):
                    name = m.get("name", "")
                    methods = m.get("supportedGenerationMethods", [])
                    if (
                        "generateContent" in methods
                        and "flash" in name.lower()
                        and "2.5" not in name
                        and "2.0" not in name
                        and "1.5" not in name
                        and name not in models
                    ):
                        models.append(name)
        except Exception:
            pass

        for model in models[:4]:
            try:
                model_path = model if model.startswith("models/") else f"models/{model}"
                url = f"{base_url}/{model_path}:generateContent?key={api_key}"
                payload = {
                    "systemInstruction": {"parts": [{"text": system_prompt}]},
                    "contents": [{"role": "user", "parts": [{"text": prompt_text}]}],
                    "generationConfig": {
                        "temperature": 0.9,
                        "maxOutputTokens": 90,
                    },
                }
                resp = await client.post(url, json=payload)
                if resp.status_code != 200:
                    raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:200]}")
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
    base_url = "https://api.groq.com/openai/v1"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    models = ["llama-3.3-70b-versatile", "openai/gpt-oss-20b", "qwen/qwen3-32b"]
    last_err = None
    async with httpx.AsyncClient(timeout=15.0) as client:
        try:
            m_resp = await client.get(f"{base_url}/models", headers=headers)
            if m_resp.status_code == 200:
                available = [
                    m["id"]
                    for m in m_resp.json().get("data", [])
                    if "whisper" not in m["id"].lower() and "guard" not in m["id"].lower()
                ]
                if available:
                    models = available[:4]
        except Exception:
            pass

        for model in models:
            try:
                payload = {
                    "model": model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": prompt_text},
                    ],
                    "temperature": 0.9,
                    "max_tokens": 90,
                }
                resp = await client.post(f"{base_url}/chat/completions", headers=headers, json=payload)
                if resp.status_code != 200:
                    raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:200]}")
                data = resp.json()
                choices = data.get("choices", [])
                if choices:
                    text = choices[0].get("message", {}).get("content", "").strip()
                    if text:
                        return text
            except Exception as e:
                last_err = e
                continue
    if last_err:
        raise last_err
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
    global LAST_AI_ERROR
    system_prompt = _build_system_prompt(bot_name, group_title)
    recent_chat = "\n".join(history[-10:])
    reply_note = f"(Is message par reply kiya gaya hai: '{replied_context}')\n" if replied_context else ""
    prompt_text = (
        f"Group ki recorded recent chat:\n{recent_chat}\n\n"
        f"{reply_note}"
        f"Ab {sender_name} ne likha: \"{user_text}\"\n"
        f"{bot_name} bankar ek natural chhota reply likho:"
    )

    gemini_key = get_clean_gemini_key()
    groq_key = get_clean_groq_key()

    # 1. Try Gemini 3.5 Flash-Lite first
    if gemini_key:
        try:
            ans = await fetch_gemini_reply(prompt_text, system_prompt, gemini_key)
            if ans:
                LAST_AI_ERROR = ""
                return ans
        except Exception as e:
            LAST_AI_ERROR = f"Gemini Error: {e}"
            logger.error(LAST_AI_ERROR)

    # 2. Fallback to Groq if Gemini fails
    if groq_key:
        try:
            ans = await fetch_groq_reply(prompt_text, system_prompt, groq_key)
            if ans:
                LAST_AI_ERROR = ""
                return ans
        except Exception as e:
            LAST_AI_ERROR = f"Groq Error: {e}"
            logger.error(LAST_AI_ERROR)

    if not groq_key and not gemini_key:
        LAST_AI_ERROR = "GROQ_API_KEY ya GEMINI_API_KEY Railway Variables mein set nahi hai."

    last = LAST_FALLBACK.get(chat_id, "")
    choices = [r for r in FALLBACK_REPLIES if r != last]
    chosen = random.choice(choices) if choices else random.choice(FALLBACK_REPLIES)
    LAST_FALLBACK[chat_id] = chosen
    return chosen


def attach_assistant_handlers(client: Client, assistant_id: int, assistant_name: str) -> None:
    """
    Attaches auto group-discovery, permanent MongoDB chat recording, and realistic human AI replies.
    """

    @client.on_message(filters.group & ~filters.me, group=10)
    async def auto_group_sync_and_chat(_, message: Message):
        chat = message.chat
        if not chat or chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
            return

        title = chat.title or f"Group {chat.id}"
        await db.allow_group(chat.id, title)

        if not message.text or message.text.startswith("/"):
            return

        sender_name = (
            message.from_user.first_name
            if message.from_user and message.from_user.first_name
            else "Member"
        )

        # Permanently record every group message in MongoDB/JSON
        history = await db.append_chat_message(chat.id, f"{sender_name}: {message.text}")

        if not await db.get_auto_chat():
            return

        is_replied_to_me = bool(
            message.reply_to_message
            and message.reply_to_message.from_user
            and message.reply_to_message.from_user.id == assistant_id
        )
        is_mentioned = assistant_name.lower() in message.text.lower()

        now = time.time()
        if not is_replied_to_me and (now - LAST_GROUP_REPLY_AT.get(chat.id, 0.0) < 3.0):
            return

        if not (is_replied_to_me or is_mentioned or random.random() < 0.50):
            return

        key = (assistant_id, chat.id)
        if not is_replied_to_me and (now - LAST_REPLY_AT.get(key, 0.0) < config.CHAT_COOLDOWN):
            return

        LAST_REPLY_AT[key] = now
        LAST_GROUP_REPLY_AT[chat.id] = now

        replied_context = ""
        if message.reply_to_message and message.reply_to_message.text:
            replied_context = message.reply_to_message.text[:120]

        reply_text = await generate_human_ai_reply(
            history=history,
            sender_name=sender_name,
            user_text=message.text,
            bot_name=assistant_name,
            group_title=title,
            replied_context=replied_context,
            chat_id=chat.id,
        )

        reply_text = reply_text.strip().strip('"').strip("'")
        if reply_text.lower().startswith(f"{assistant_name.lower()}:"):
            reply_text = reply_text.split(":", 1)[1].strip()

        try:
            await client.send_chat_action(chat.id, ChatAction.TYPING)
            typing_delay = min(3.5, max(1.0, len(reply_text) * 0.05))
            await asyncio.sleep(typing_delay)
            await message.reply_text(reply_text)
            await db.append_chat_message(chat.id, f"{assistant_name}: {reply_text}")
        except Exception as e:
            logger.debug(f"Auto-chat skipped in {chat.id}: {e}")
