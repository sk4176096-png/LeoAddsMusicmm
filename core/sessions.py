import logging
from typing import Dict, Tuple, Optional
from pyrogram import Client
from pytgcalls import PyTgCalls
from pytgcalls.types import MediaStream
import config
from core.accounts import db

logger = logging.getLogger("LeoMultiIDManager")

# Default silent/sample audio stream to stay connected in Voice Chat
SILENT_STREAM = "http://docs.evostream.com/sample_content/assets/sintel1m720p.mp4"


class SessionManager:
    """Handles Multiple Pyrogram String Sessions and Voice Chat (PyTgCalls) instances."""

    def __init__(self):
        self.clients: Dict[int, Client] = {}
        self.calls: Dict[int, PyTgCalls] = {}
        self.meta: Dict[int, dict] = {}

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

            call_client = PyTgCalls(client)
            await call_client.start()

            self.clients[me.id] = client
            self.calls[me.id] = call_client
            self.meta[me.id] = {
                "user_id": me.id,
                "name": me.first_name or "User",
                "username": me.username or "",
            }

            await db.add_session(
                user_id=me.id,
                name=me.first_name or "User",
                username=me.username,
                string_session=string_session,
            )
            return True, f"{me.first_name} (`{me.id}`)"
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


session_manager = SessionManager()
