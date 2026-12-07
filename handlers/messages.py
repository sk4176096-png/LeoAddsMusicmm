from pyrogram import Client, filters
from pyrogram.types import Message
from handlers.admin import owner_filter
from core.broadcast import broadcast_to_allowed_groups


def register_message_handlers(bot: Client):
    @bot.on_message(filters.command("broadcast") & owner_filter)
    async def broadcast_cmd(_, message: Message):
        if not message.reply_to_message:
            return await message.reply_text(
                "Kisi message (Text, Photo, Video, Document) ko **Reply** karke `/broadcast` likhein."
            )

        status = await message.reply_text(
            "Sabhi active IDs se auto-detected groups mein broadcast shuru ho raha hai..."
        )
        result = await broadcast_to_allowed_groups(message.reply_to_message)

        if "error" in result:
            return await status.edit_text(f"Error: {result['error']}")

        report = (
            "**Broadcast Pura Hua!**\n\n"
            f"- **Active IDs:** `{result['accounts_count']}`\n"
            f"- **Total Groups:** `{result['groups_count']}`\n"
            f"- **Total Sent:** `{result['total_sent']}`\n"
            f"- **Failed:** `{result['total_failed']}`\n\n"
            f"**Account Report:**\n{result['details']}"
        )
        await status.edit_text(report)
