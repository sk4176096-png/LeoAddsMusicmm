import asyncio
import logging
from pyrogram import Client, idle
import config
from core.sessions import session_manager
from core.voice_tts import ensure_vc_greeting_audio
from handlers.admin import register_admin_handlers
from handlers.messages import register_message_handlers

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger("LeoMultiIDManager")


async def main():
    if not config.API_ID or not config.API_HASH or not config.BOT_TOKEN:
        raise RuntimeError("API_ID, API_HASH, aur BOT_TOKEN ko .env / Railway Variables mein set karna zaroori hai!")

    # Pre-generate female voice greeting audio ("Hello, aap kaise ho?") for VC joins
    await ensure_vc_greeting_audio()

    bot = Client(
        name="LeoMultiIDControllerBot",
        api_id=config.API_ID,
        api_hash=config.API_HASH,
        bot_token=config.BOT_TOKEN,
    )

    register_admin_handlers(bot)
    register_message_handlers(bot)

    await bot.start()
    me = await bot.get_me()
    logger.info(f"Admin Controller Bot started as @{me.username} ({me.id}) | OWNER_ID={config.OWNER_ID}")

    await session_manager.load_all_from_db()
    logger.info(f"Loaded {len(session_manager.clients)} Telegram String Session(s).")

    await idle()

    for uid in list(session_manager.clients.keys()):
        await session_manager.stop_session(uid)
    await bot.stop()


if __name__ == "__main__":
    asyncio.run(main())
