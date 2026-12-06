import logging
from pyrogram import Client, filters
from pyrogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery
import config
from core.accounts import db
from core.sessions import session_manager

logger = logging.getLogger("LeoMultiIDManager")

# In-memory state for interactive session input
WAITING_FOR_SESSION = set()


def is_owner(_, __, message: Message) -> bool:
    user = message.from_user
    if not user:
        return False
    if user.id != config.OWNER_ID:
        logger.warning(f"Unauthorized access attempt by User ID: {user.id} (Expected OWNER_ID: {config.OWNER_ID})")
        return False
    return True


owner_filter = filters.create(is_owner)


def get_admin_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("+ Add String Session", callback_data="panel_add_session"),
                InlineKeyboardButton("Active IDs", callback_data="panel_list_ids"),
            ],
            [
                InlineKeyboardButton("Allowed Groups", callback_data="panel_list_groups"),
                InlineKeyboardButton("Voice Chat Help", callback_data="panel_vc_help"),
            ],
            [
                InlineKeyboardButton("Broadcast Guide", callback_data="panel_broadcast_help"),
                InlineKeyboardButton("Refresh Status", callback_data="panel_refresh"),
            ],
        ]
    )


async def send_panel(target, welcome: bool = False):
    active_count = len(session_manager.clients)
    groups = await db.get_allowed_groups()
    header = (
        "**Welcome to LeoMultiIDManager!**\n"
        "Multi-Account Management, Allowed Group Broadcast & Voice Chat Controller.\n\n"
        if welcome
        else ""
    )
    text = (
        f"{header}"
        "**Admin Control Panel**\n\n"
        f"- **Active Telegram IDs:** `{active_count}`\n"
        f"- **Allowed Broadcast Groups:** `{len(groups)}`\n"
        f"- **Broadcast Delay:** `{config.BROADCAST_DELAY}s`\n\n"
        "Niche diye gaye buttons se sabhi accounts, groups aur voice chat control karein:"
    )
    if isinstance(target, Message):
        await target.reply_text(text, reply_markup=get_admin_keyboard())
    elif isinstance(target, CallbackQuery):
        await target.message.edit_text(text, reply_markup=get_admin_keyboard())


def register_admin_handlers(bot: Client):
    @bot.on_message(filters.command(["start", "panel"]) & owner_filter)
    async def panel_cmd(_, message: Message):
        WAITING_FOR_SESSION.discard(message.from_user.id)
        is_start = message.text.lower().startswith("/start")
        await send_panel(message, welcome=is_start)

    @bot.on_message(filters.command("addsession") & owner_filter)
    async def add_session_cmd(_, message: Message):
        parts = message.text.split(maxsplit=1)
        if len(parts) < 2:
            WAITING_FOR_SESSION.add(message.from_user.id)
            return await message.reply_text(
                "Apna **Pyrogram String Session** bhejein.\n"
                "(Cancel karne ke liye `/panel` likhein)"
            )

        session_str = parts[1].strip()
        status_msg = await message.reply_text("String Session login ho raha hai...")
        ok, info = await session_manager.start_session(session_str)
        if ok:
            await status_msg.edit_text(f"Naya account jud gaya: {info}")
        else:
            await status_msg.edit_text(f"Login failed: `{info}`")

    @bot.on_message(filters.text & filters.private & owner_filter, group=1)
    async def catch_session_input(_, message: Message):
        uid = message.from_user.id
        if uid not in WAITING_FOR_SESSION or message.text.startswith("/"):
            return
        WAITING_FOR_SESSION.discard(uid)
        session_str = message.text.strip()
        status_msg = await message.reply_text("String Session check kiya ja raha hai...")
        ok, info = await session_manager.start_session(session_str)
        if ok:
            await status_msg.edit_text(f"Account successfully jud gaya: {info}")
        else:
            await status_msg.edit_text(f"Invalid String Session:\n`{info}`")

    @bot.on_message(filters.command("delsession") & owner_filter)
    async def del_session_cmd(_, message: Message):
        parts = message.text.split(maxsplit=1)
        if len(parts) < 2 or not parts[1].strip().isdigit():
            return await message.reply_text("Use: `/delsession <user_id>`")
        target_id = int(parts[1].strip())
        await session_manager.stop_session(target_id)
        removed = await db.remove_session(target_id)
        if removed:
            await message.reply_text(f"ID `{target_id}` ko hata diya gaya hai.")
        else:
            await message.reply_text("Yeh ID database mein nahi mili.")

    @bot.on_message(filters.command("allow") & owner_filter)
    async def allow_group_cmd(_, message: Message):
        parts = message.text.split(maxsplit=2)
        if len(parts) >= 2:
            try:
                chat_id = int(parts[1])
                title = parts[2] if len(parts) > 2 else f"Group {chat_id}"
            except ValueError:
                return await message.reply_text("Sahi Chat ID dein (jaise `-1001234567890`).")
        elif message.chat.type != "private":
            chat_id = message.chat.id
            title = message.chat.title or str(chat_id)
        else:
            return await message.reply_text("Use: `/allow -1001234567890 Group Name` ya group mein jaakar `/allow` likhein.")

        await db.allow_group(chat_id, title)
        await message.reply_text(f"Group ko broadcast ki permission mil gayi:\n**{title}** (`{chat_id}`)")

    @bot.on_message(filters.command("disallow") & owner_filter)
    async def disallow_group_cmd(_, message: Message):
        parts = message.text.split(maxsplit=1)
        if len(parts) >= 2:
            try:
                chat_id = int(parts[1])
            except ValueError:
                return await message.reply_text("Sahi Chat ID dein.")
        elif message.chat.type != "private":
            chat_id = message.chat.id
        else:
            return await message.reply_text("Use: `/disallow -1001234567890`")

        removed = await db.disallow_group(chat_id)
        if removed:
            await message.reply_text(f"Group `{chat_id}` ki permission hata di gayi.")
        else:
            await message.reply_text("Yeh group Allowed List mein nahi tha.")

    @bot.on_message(filters.command("joinvc") & owner_filter)
    async def join_vc_cmd(_, message: Message):
        parts = message.text.split(maxsplit=2)
        if len(parts) < 2:
            return await message.reply_text("Use: `/joinvc <chat_id> [optional_stream_url]`")
        try:
            chat_id = int(parts[1])
        except ValueError:
            return await message.reply_text("Invalid Chat ID.")

        stream_url = parts[2] if len(parts) > 2 else None
        wait = await message.reply_text("Sabhi active IDs ko Voice Chat se joda ja raha hai...")
        res = await session_manager.join_vc_all(chat_id, stream_url)
        lines = [f"- `{uid}`: {status}" for uid, status in res.items()] or ["Koi active ID nahi hai."]
        await wait.edit_text("**Voice Chat Join Report:**\n\n" + "\n".join(lines))

    @bot.on_message(filters.command("leavevc") & owner_filter)
    async def leave_vc_cmd(_, message: Message):
        parts = message.text.split(maxsplit=1)
        if len(parts) < 2:
            return await message.reply_text("Use: `/leavevc <chat_id>`")
        try:
            chat_id = int(parts[1])
        except ValueError:
            return await message.reply_text("Invalid Chat ID.")

        res = await session_manager.leave_vc_all(chat_id)
        lines = [f"- `{uid}`: {status}" for uid, status in res.items()] or ["Koi active ID nahi hai."]
        await message.reply_text("**Voice Chat Leave Report:**\n\n" + "\n".join(lines))

    @bot.on_callback_query(owner_filter)
    async def panel_callbacks(_, query: CallbackQuery):
        data = query.data
        back_btn = InlineKeyboardMarkup([[InlineKeyboardButton("Back to Panel", callback_data="panel_refresh")]])

        if data == "panel_refresh":
            WAITING_FOR_SESSION.discard(query.from_user.id)
            await send_panel(query)

        elif data == "panel_add_session":
            WAITING_FOR_SESSION.add(query.from_user.id)
            await query.message.edit_text(
                "**Naya String Session Jodein**\n\n"
                "Apna Pyrogram String Session seedhe yahan paste karein aur bhejein.",
                reply_markup=back_btn,
            )

        elif data == "panel_list_ids":
            if not session_manager.meta:
                txt = "Abhi koi bhi Telegram ID login nahi hai."
            else:
                rows = [
                    f"- **{m['name']}** (@{m['username'] or 'N/A'}) — `{uid}`"
                    for uid, m in session_manager.meta.items()
                ]
                txt = (
                    "**Active Telegram IDs:**\n\n"
                    + "\n".join(rows)
                    + "\n\nHatane ke liye: `/delsession <user_id>`"
                )
            await query.message.edit_text(txt, reply_markup=back_btn)

        elif data == "panel_list_groups":
            groups = await db.get_allowed_groups()
            if not groups:
                txt = "Koi bhi Allowed Group nahi joda gaya hai.\nJodne ke liye: `/allow -100xxxx GroupName`"
            else:
                rows = [f"- **{g['title']}** (`{g['chat_id']}`)" for g in groups]
                txt = (
                    "**Allowed Groups:**\n\n"
                    + "\n".join(rows)
                    + "\n\nHatane ke liye: `/disallow <chat_id>`"
                )
            await query.message.edit_text(txt, reply_markup=back_btn)

        elif data == "panel_vc_help":
            await query.message.edit_text(
                "**Voice Chat Support Commands:**\n\n"
                "- `/joinvc <chat_id>` — Sabhi active IDs ko group ke Voice Chat mein jodein.\n"
                "- `/leavevc <chat_id>` — Sabhi IDs ko Voice Chat se bahar nikalein.",
                reply_markup=back_btn,
            )

        elif data == "panel_broadcast_help":
            await query.message.edit_text(
                "**Group Message Broadcast Guide:**\n\n"
                "1. Pehle `/allow <chat_id>` se groups ko permission dein.\n"
                "2. Kisi bhi text, photo ya video message ko Reply karke `/broadcast` likhein.\n"
                "3. Sabhi active IDs sirf allowed groups mein woh message bhej dengi.",
                reply_markup=back_btn,
            )
