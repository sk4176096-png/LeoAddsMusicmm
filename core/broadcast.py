import asyncio
from typing import Dict, Any
from pyrogram.types import Message
from pyrogram.errors import FloodWait, ChatWriteForbidden, UserBannedInChannel
import config
from core.accounts import db
from core.sessions import session_manager


async def broadcast_to_allowed_groups(source_message: Message) -> Dict[str, Any]:
    """
    Broadcasts a message across all active Telegram IDs ONLY to detected/allowed groups.
    """
    allowed_groups = await db.get_allowed_groups()
    active_clients = session_manager.clients

    if not allowed_groups:
        return {"error": "Koi bhi Group nahi mila. Pehle /addsession se ID add karein ya /syncgroups chalayein."}

    if not active_clients:
        return {"error": "Koi bhi String Session ID active nahi hai. Pehle /addsession se ID add karein."}

    total_sent = 0
    total_failed = 0
    details = []

    for uid, client in active_clients.items():
        account_name = session_manager.meta.get(uid, {}).get("name", str(uid))
        acc_sent = 0
        acc_fail = 0

        for grp in allowed_groups:
            chat_id = grp["chat_id"]
            try:
                if source_message.text:
                    await client.send_message(chat_id, source_message.text)
                elif source_message.photo:
                    await client.send_photo(
                        chat_id,
                        source_message.photo.file_id,
                        caption=source_message.caption or "",
                    )
                elif source_message.video:
                    await client.send_video(
                        chat_id,
                        source_message.video.file_id,
                        caption=source_message.caption or "",
                    )
                elif source_message.document:
                    await client.send_document(
                        chat_id,
                        source_message.document.file_id,
                        caption=source_message.caption or "",
                    )
                else:
                    await source_message.copy(chat_id)

                acc_sent += 1
                total_sent += 1
            except FloodWait as fw:
                await asyncio.sleep(fw.value + 1)
                try:
                    await source_message.copy(chat_id)
                    acc_sent += 1
                    total_sent += 1
                except Exception:
                    acc_fail += 1
                    total_failed += 1
            except (ChatWriteForbidden, UserBannedInChannel, Exception):
                acc_fail += 1
                total_failed += 1

            await asyncio.sleep(config.BROADCAST_DELAY)

        details.append(f"- **{account_name}** (`{uid}`): Sent {acc_sent} | Failed {acc_fail}")

    return {
        "total_sent": total_sent,
        "total_failed": total_failed,
        "groups_count": len(allowed_groups),
        "accounts_count": len(active_clients),
        "details": "\n".join(details),
    }
