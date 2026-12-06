import asyncio
import logging
from typing import Dict, List, Tuple, Optional
from pyrogram import Client
from pyrogram.enums import ChatType
from pytgcalls import PyTgCalls
from pytgcalls.types import MediaStream
import config
from core.accounts import db
from core.chat_ai import attach_assistant_handlers

logger = logging.getLogger("LeoMultiIDManager")

# Default silent/sample audio stream to stay connected in Voice Chat
SILENT_STREAM = "http://docs.evostream.com/sample_content/assets/sintel1m720p.mp4"


class SessionManager:
    """Handles Multiple Pyrogram String Sessions, Auto Group Sync, and Voice Chat."""

    def __init__(self):
        self.clients: Dict[int, Client] = {}
        self.calls: Dict[int, PyTgCalls] = {}
        self.meta: Dict[int, dict] = {}

    async def sync_groups_for_client(self, client: Client) -> int:
        """Automatically scans all groups/supergroups the assistant ID is in and saves them."""
        count = 0
        try:
            async for dialog in client.get_dialogs():
                chat = dialog.chat
                if chat and chat.type in (ChatType.GROUP, ChatType.SUPERGROUP):
                    title = chat.title or f"Group {chat.id}"
                    await db.allow_group(chat.id, title)
                    count += 1
        except Exception as e:
            logger.error(f"Error syncing dialogs: {e}")
        return count

    async def sync_all_groups(self) -> int:
        for client in list(self.clients.values()):
            await self.sync_groups_for_client(client)
        groups = await db.get_allowed_groups()
        return len(groups)

    async def start_session(self, string_session: str) -> Tuple[bool, str]:
        try:
            client = Client(
                name=f"leo_user_{abs(hash(string_session)) % 100000}",
                api_id=config.API_ID,
                api_hash=config.API_HASH,
                session_string=string_session,
                in_memory=True,
            )
            await client.start()
            me = await client.get_me()

            if me.id in self.clients:
                await self.stop_session(me.id)

            assistant_name = me.first_name or "Assistant"
            attach_assistant_handlers(client, me.id, assistant_name)

            call_client = PyTgCalls(client)
            await call_client.start()

            self.clients[me.id] = client
            self.calls[me.id] = call_client
            self.meta[me.id] = {
                "user_id": me.id,
                "name": assistant_name,
                "username": me.username or "",
            }

            await db.add_session(
                user_id=me.id,
                name=assistant_name,
                username=me.username,
                string_session=string_session,
            )

            # Automatically fetch all groups where this assistant ID is a member
            synced = await self.sync_groups_for_client(client)
            return True, f"{assistant_name} (`{me.id}`) — **{synced} Groups** auto-synced!"
        except Exception as e:
            logger.error(f"Failed to start session: {e}")
            return False, str(e)

    async def stop_session(self, user_id: int) -> bool:
        client = self.clients.pop(user_id, None)
        self.calls.pop(user_id, None)
        self.meta.pop(user_id, None)
        if client:
            try:
                await client.stop()
            except Exception:
                pass
            return True
        return False

    async def load_all_from_db(self) -> None:
        for raw_session in config.INITIAL_SESSIONS:
            await self.start_session(raw_session)

        saved = await db.get_sessions()
        for item in saved:
            if item["user_id"] not in self.clients:
                await self.start_session(item["string_session"])

    async def join_vc_all(self, chat_id: int, stream_url: Optional[str] = None) -> Dict[int, str]:
        results = {}
        media = stream_url or SILENT_STREAM
        for uid, call in self.calls.items():
            try:
                await call.play(chat_id, MediaStream(media))
                results[uid] = "Joined VC"
            except Exception as e:
                results[uid] = f"Error: {e}"
        return results

    async def leave_vc_all(self, chat_id: int) -> Dict[int, str]:
        results = {}
        for uid, call in self.calls.items():
            try:
                await call.leave_call(chat_id)
                results[uid] = "Left VC"
            except Exception as e:
                results[uid] = f"Error: {e}"
        return results

    async def join_vc_multi_groups(
        self, chat_ids: List[int], stream_url: Optional[str] = None
    ) -> Dict[int, Dict[int, str]]:
        report: Dict[int, Dict[int, str]] = {}
        for cid in chat_ids:
            report[cid] = await self.join_vc_all(cid, stream_url)
            await asyncio.sleep(1.0)
        return report

    async def leave_vc_multi_groups(self, chat_ids: List[int]) -> Dict[int, Dict[int, str]]:
        report: Dict[int, Dict[int, str]] = {}
        for cid in chat_ids:
            report[cid] = await self.leave_vc_all(cid)
            await asyncio.sleep(1.0)
        return report


session_manager = SessionManager()
