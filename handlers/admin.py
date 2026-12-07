import logging
import re
from pyrogram import Client, filters
from pyrogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery
import config
from core.accounts import db
from core.sessions import session_manager
from core import chat_ai

logger = logging.getLogger("LeoMultiIDManager")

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


def parse_chat_ids(raw_text: str):
    return [int(x) for x in re.findall(r"-?\d+", raw_text)]


def get_admin_keyboard(auto_chat_on: bool) -> InlineKeyboardMarkup:
    chat_label = "Real AI Chat: ON" if auto_chat_on else "Real AI Chat: OFF"
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("+ Add String Session", callback_data="panel_add_session"),
                InlineKeyboardButton("Active IDs", callback_data="panel_list_ids"),
            ],
            [
                InlineKeyboardButton("Auto-Detected Groups", callback_data="panel_list_groups"),
                InlineKeyboardButton("Sync Groups Now", callback_data="panel_sync_groups"),
            ],
            [
                InlineKeyboardButton("Join All Groups VC", callback_data="panel_join_all_vc"),
                InlineKeyboardButton("Leave All Groups VC", callback_data="panel_leave_all_vc"),
            ],
            [
                InlineKeyboardButton(chat_label, callback_data="panel_toggle_chat"),
                InlineKeyboardButton("Test AI Now", callback_data="panel_test_ai"),
            ],
            [
                InlineKeyboardButton("Commands Help", callback_data="panel_vc_help"),
                InlineKeyboardButton("Refresh Status", callback_data="panel_refresh"),
            ],
        ]
    )


async def send_panel(target, welcome: bool = False):
    active_count = len(session_manager.clients)
    groups = await db.get_allowed_groups()
    auto_chat_on = await db.get_auto_chat()
    ai_status = chat_ai.get_ai_engine_status()
    err_note = f"\n- **Last AI Warning:** `{chat_ai.LAST_AI_ERROR}`" if chat_ai.LAST_AI_ERROR else ""
    header = (
        "**Welcome to LeoMultiIDManager!**\n"
        "Auto Group Detection, Realistic Human AI Chat, Broadcast & Girl-Voice VC Joiner.\n\n"
        if welcome
        else ""
    )
    text = (
        f"{header}"
        "**Admin Control Panel**\n\n"
        f"- **Active Assistant IDs:** `{active_count}`\n"
        f"- **Auto-Detected Groups:** `{len(groups)}`\n"
        f"- **Real AI Group Chat:** `{'ON' if auto_chat_on else 'OFF'}` ({ai_status})\n"
        f"- **VC Join Voice:** `Female Voice ('{config.VC_GREETING_TEXT}')`{err_note}\n\n"
        "Jis bhi group mein aapki Assistant ID hogi, wahan woh ekdam real insaan ki tarah Hinglish mein chat karegi aur VC mein jaate hi ladki ki awaaz mein 'Hello, aap kaise ho?' bolegi:"
    )
    kb = get_admin_keyboard(auto_chat_on)
    if isinstance(target, Message):
        await target.reply_text(text, reply_markup=kb)
    elif isinstance(target, CallbackQuery):
        await target.message.edit_text(text, reply_markup=kb)


def register_admin_handlers(bot: Client):
    @bot.on_message(filters.command(["start", "panel"]) & owner_filter)
    async def panel_cmd(_, message: Message):
        WAITING_FOR_SESSION.discard(message.from_user.id)
        is_start = message.text.lower().startswith("/start")
        await send_panel(message, welcome=is_start)

    @bot.on_message(filters.command("testai") & owner_filter)
    async def test_ai_cmd(_, message: Message):
        wait = await message.reply_text("Real AI Engine check ho raha hai...")
        reply = await chat_ai.generate_human_ai_reply(
            history=["Leo: bhai aaj mausam kaisa hai?"],
            sender_name="Leo",
            user_text="bhai aaj mausam kaisa hai?",
            bot_name="Assistant",
            group_title="Test Group",
            chat_id=message.chat.id,
        )
        err = f"\n\n**Error Log:** `{chat_ai.LAST_AI_ERROR}`" if chat_ai.LAST_AI_ERROR else "\n\n**Status:** Real AI 100% Working!"
        await wait.edit_text(f"**AI Sample Reply:** {reply}{err}")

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
        status_msg = await message.reply_text("String Session login aur groups auto-sync ho rahe hain...")
        ok, info = await session_manager.start_session(session_str)
        if ok:
            await status_msg.edit_text(f"Naya account jud gaya:\n{info}")
        else:
            await status_msg.edit_text(f"Login failed: `{info}`")

    @bot.on_message(filters.text & filters.private & owner_filter, group=1)
    async def catch_session_input(_, message: Message):
        uid = message.from_user.id
        if uid not in WAITING_FOR_SESSION or message.text.startswith("/"):
            return
        WAITING_FOR_SESSION.discard(uid)
        session_str = message.text.strip()
        status_msg = await message.reply_text("String Session check aur groups auto-sync ho rahe hain...")
        ok, info = await session_manager.start_session(session_str)
        if ok:
            await status_msg.edit_text(f"Account successfully jud gaya:\n{info}")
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

    @bot.on_message(filters.command("syncgroups") & owner_filter)
    async def sync_groups_cmd(_, message: Message):
        if not session_manager.clients:
            return await message.reply_text("Pehle `/addsession` se koi Assistant ID add karein.")
        wait = await message.reply_text("Sabhi Assistant IDs ke groups automatic scan ho rahe hain...")
        total = await session_manager.sync_all_groups()
        await wait.edit_text(f"Sync complete! Total **{total} Groups** automatic save ho gaye hain.")

    @bot.on_message(filters.command("autochat") & owner_filter)
    async def auto_chat_cmd(_, message: Message):
        parts = message.text.split(maxsplit=1)
        if len(parts) < 2 or parts[1].strip().lower() not in ("on", "off"):
            current = await db.get_auto_chat()
            return await message.reply_text(
                f"Abhi Real AI Chat **{'ON' if current else 'OFF'}** hai.\n"
                "Badalne ke liye likhein: `/autochat on` ya `/autochat off`"
            )
        state = parts[1].strip().lower() == "on"
        await db.set_auto_chat(state)
        await message.reply_text(f"Realistic AI Group Chat ab **{'ON' if state else 'OFF'}** kar diya gaya hai!")

    @bot.on_message(filters.command("allow") & owner_filter)
    async def allow_group_cmd(_, message: Message):
        parts = message.text.split(maxsplit=1)
        if len(parts) >= 2:
            chat_ids = parse_chat_ids(parts[1])
            if not chat_ids:
                return await message.reply_text("Sahi Chat ID dein (jaise `/allow -1001234567890`).")
            for cid in chat_ids:
                await db.allow_group(cid, f"Group {cid}")
            return await message.reply_text(f"**{len(chat_ids)} Group(s)** ko list mein add kar diya gaya hai!")
        elif message.chat.type != "private":
            await db.allow_group(message.chat.id, message.chat.title or str(message.chat.id))
            return await message.reply_text("Group ko list mein add kar diya gaya!")
        return await message.reply_text("Use: `/allow -1001234567890` ya `/syncgroups` chalayein.")

    @bot.on_message(filters.command("disallow") & owner_filter)
    async def disallow_group_cmd(_, message: Message):
        parts = message.text.split(maxsplit=1)
        if len(parts) >= 2:
            chat_ids = parse_chat_ids(parts[1])
            if not chat_ids:
                return await message.reply_text("Sahi Chat ID dein.")
            removed_count = sum([1 for cid in chat_ids if await db.disallow_group(cid)])
            return await message.reply_text(f"{removed_count} group(s) ko list se hata diya gaya.")
        return await message.reply_text("Use: `/disallow -1001234567890`")

    @bot.on_message(filters.command("joinvc") & owner_filter)
    async def join_vc_cmd(_, message: Message):
        parts = message.text.split(maxsplit=1)
        if len(parts) < 2:
            return await message.reply_text(
                "Ek ya ek saath kai Group IDs dein:\n"
                "`/joinvc -100111 -100222` ya sabhi groups ke liye `/joinallvc`"
            )

        tokens = parts[1].strip().split()
        stream_url = None
        if tokens and (tokens[-1].startswith("http://") or tokens[-1].startswith("https://")):
            stream_url = tokens.pop()

        chat_ids = parse_chat_ids(" ".join(tokens))
        if not chat_ids:
            return await message.reply_text("Invalid Chat ID(s).")

        if not session_manager.calls:
            return await message.reply_text("Koi active ID nahi hai. Pehle /addsession se ID add karein.")

        wait = await message.reply_text(
            f"Sabhi active IDs ko **{len(chat_ids)} Group(s)** ke Voice Chat mein joda ja raha hai..."
        )
        multi_res = await session_manager.join_vc_multi_groups(chat_ids, stream_url)

        blocks = []
        for cid, res in multi_res.items():
            lines = [f"  - `{uid}`: {status}" for uid, status in res.items()]
            blocks.append(f"**Group `{cid}`:**\n" + "\n".join(lines))

        await wait.edit_text("**Multi-Group Voice Chat Join Report:**\n\n" + "\n\n".join(blocks))

    @bot.on_message(filters.command("leavevc") & owner_filter)
    async def leave_vc_cmd(_, message: Message):
        parts = message.text.split(maxsplit=1)
        if len(parts) < 2:
            return await message.reply_text("Use: `/leavevc -100111 -100222` ya `/leaveallvc`")

        chat_ids = parse_chat_ids(parts[1])
        if not chat_ids:
            return await message.reply_text("Invalid Chat ID(s).")

        wait = await message.reply_text(f"**{len(chat_ids)} Group(s)** ke Voice Chat se leave kiya ja raha hai...")
        multi_res = await session_manager.leave_vc_multi_groups(chat_ids)

        blocks = []
        for cid, res in multi_res.items():
            lines = [f"  - `{uid}`: {status}" for uid, status in res.items()]
            blocks.append(f"**Group `{cid}`:**\n" + "\n".join(lines))

        await wait.edit_text("**Multi-Group Voice Chat Leave Report:**\n\n" + "\n\n".join(blocks))

    @bot.on_message(filters.command("joinallvc") & owner_filter)
    async def join_all_vc_cmd(_, message: Message):
        groups = await db.get_allowed_groups()
        if not groups:
            return await message.reply_text("Koi bhi Group nahi mila. Pehle `/syncgroups` chalayein.")
        if not session_manager.calls:
            return await message.reply_text("Koi active ID nahi hai.")

        parts = message.text.split(maxsplit=1)
        stream_url = parts[1].strip() if len(parts) > 1 else None
        chat_ids = [g["chat_id"] for g in groups]

        wait = await message.reply_text(
            f"Sabhi **{len(groups)} Auto-Detected Groups** ke VC mein ek saath join ho raha hai..."
        )
        multi_res = await session_manager.join_vc_multi_groups(chat_ids, stream_url)

        blocks = []
        for cid, res in multi_res.items():
            lines = [f"  - `{uid}`: {status}" for uid, status in res.items()]
            blocks.append(f"**Group `{cid}`:**\n" + "\n".join(lines))

        await wait.edit_text("**All Groups VC Join Report:**\n\n" + "\n\n".join(blocks))

    @bot.on_message(filters.command("leaveallvc") & owner_filter)
    async def leave_all_vc_cmd(_, message: Message):
        groups = await db.get_allowed_groups()
        if not groups:
            return await message.reply_text("Koi bhi Group nahi mila.")

        chat_ids = [g["chat_id"] for g in groups]
        wait = await message.reply_text(
            f"Sabhi **{len(groups)} Groups** ke VC se leave kiya ja raha hai..."
        )
        multi_res = await session_manager.leave_vc_multi_groups(chat_ids)

        blocks = []
        for cid, res in multi_res.items():
            lines = [f"  - `{uid}`: {status}" for uid, status in res.items()]
            blocks.append(f"**Group `{cid}`:**\n" + "\n".join(lines))

        await wait.edit_text("**All Groups VC Leave Report:**\n\n" + "\n\n".join(blocks))

    @bot.on_callback_query(owner_filter)
    async def panel_callbacks(_, query: CallbackQuery):
        data = query.data
        back_btn = InlineKeyboardMarkup([[InlineKeyboardButton("Back to Panel", callback_data="panel_refresh")]])

        if data == "panel_refresh":
            WAITING_FOR_SESSION.discard(query.from_user.id)
            await send_panel(query)

        elif data == "panel_toggle_chat":
            current = await db.get_auto_chat()
            await db.set_auto_chat(not current)
            await send_panel(query)

        elif data == "panel_test_ai":
            await query.message.edit_text("Real AI Engine test ho raha hai...")
            reply = await chat_ai.generate_human_ai_reply(
                history=["Leo: bhai aaj kya scene hai?"],
                sender_name="Leo",
                user_text="bhai aaj kya scene hai?",
                bot_name="Assistant",
                group_title="Test Group",
                chat_id=query.message.chat.id,
            )
            err = f"\n\n**Error Log:** `{chat_ai.LAST_AI_ERROR}`" if chat_ai.LAST_AI_ERROR else "\n\n**Status:** Real AI 100% Working!"
            await query.message.edit_text(
                f"**AI Sample Reply:** {reply}{err}",
                reply_markup=back_btn,
            )

        elif data == "panel_sync_groups":
            if not session_manager.clients:
                return await query.message.edit_text(
                    "Pehle `+ Add String Session` se ID add karein.", reply_markup=back_btn
                )
            await query.message.edit_text("Sabhi Assistant IDs ke groups scan ho rahe hain...")
            total = await session_manager.sync_all_groups()
            await query.message.edit_text(
                f"Sync Complete! Total **{total} Groups** automatic detect aur save ho gaye hain.",
                reply_markup=back_btn,
            )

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
                    "**Active Assistant IDs:**\n\n"
                    + "\n".join(rows)
                    + "\n\nHatane ke liye: `/delsession <user_id>`"
                )
            await query.message.edit_text(txt, reply_markup=back_btn)

        elif data == "panel_list_groups":
            groups = await db.get_allowed_groups()
            if not groups:
                txt = "Abhi koi group detect nahi hua hai.\n`Sync Groups Now` dabayein ya Assistant ID ko group mein add karein."
            else:
                rows = [f"- **{g['title']}** (`{g['chat_id']}`)" for g in groups]
                txt = (
                    "**Auto-Detected Groups:**\n\n"
                    + "\n".join(rows)
                    + "\n\nHatane ke liye: `/disallow <chat_id>`"
                )
            await query.message.edit_text(txt, reply_markup=back_btn)

        elif data == "panel_join_all_vc":
            groups = await db.get_allowed_groups()
            if not groups:
                return await query.message.edit_text(
                    "Pehle `Sync Groups Now` se groups scan karein!", reply_markup=back_btn
                )
            if not session_manager.calls:
                return await query.message.edit_text(
                    "Pehle `+ Add String Session` se ID add karein!", reply_markup=back_btn
                )
            await query.message.edit_text(
                f"Sabhi **{len(groups)} Groups** ke VC mein ek saath join ho raha hai..."
            )
            chat_ids = [g["chat_id"] for g in groups]
            multi_res = await session_manager.join_vc_multi_groups(chat_ids)
            blocks = []
            for cid, res in multi_res.items():
                lines = [f"  - `{uid}`: {status}" for uid, status in res.items()]
                blocks.append(f"**Group `{cid}`:**\n" + "\n".join(lines))
            await query.message.edit_text(
                "**All Groups VC Join Report:**\n\n" + "\n\n".join(blocks),
                reply_markup=back_btn,
            )

        elif data == "panel_leave_all_vc":
            groups = await db.get_allowed_groups()
            if not groups:
                return await query.message.edit_text(
                    "Koi bhi Group nahi hai.", reply_markup=back_btn
                )
            await query.message.edit_text(
                f"Sabhi **{len(groups)} Groups** ke VC se leave ho raha hai..."
            )
            chat_ids = [g["chat_id"] for g in groups]
            multi_res = await session_manager.leave_vc_multi_groups(chat_ids)
            blocks = []
            for cid, res in multi_res.items():
                lines = [f"  - `{uid}`: {status}" for uid, status in res.items()]
                blocks.append(f"**Group `{cid}`:**\n" + "\n".join(lines))
            await query.message.edit_text(
                "**All Groups VC Leave Report:**\n\n" + "\n\n".join(blocks),
                reply_markup=back_btn,
            )

        elif data == "panel_vc_help":
            await query.message.edit_text(
                "**All Commands Guide:**\n\n"
                "- `/testai` — Check karein ki Real AI key sahi kaam kar rahi hai ya nahi.\n"
                "- `/syncgroups` — Sabhi Assistant IDs ke groups automatic fetch karein.\n"
                "- `/autochat on` / `off` — Groups mein Real AI chat chalu/band karein.\n"
                "- `/broadcast` — Kisi message ko Reply karke sabhi groups mein bhejein.\n"
                "- `/joinallvc` — Sabhi groups ke VC mein join karein (ladki ki awaaz mein 'Hello, aap kaise ho?' bolega).\n"
                "- `/leaveallvc` — Sabhi groups ke VC se leave karein.",
                reply_markup=back_btn,
            )
