import json
import os
from typing import List, Dict, Any, Optional
import config

try:
    from motor.motor_asyncio import AsyncIOMotorClient
except ImportError:
    AsyncIOMotorClient = None


class Database:
    """Manages Multiple Telegram IDs, Sessions, Allowed Groups, Chat History, and Settings."""

    def __init__(self, json_path: str = "data.json"):
        self.json_path = json_path
        mongo_uri = os.getenv("MONGO_URI", getattr(config, "MONGO_URI", "")).strip()
        self.use_mongo = bool(mongo_uri and AsyncIOMotorClient)
        if self.use_mongo:
            self.client = AsyncIOMotorClient(mongo_uri)
            self.db = self.client["LeoMultiIDManager"]
            self.sessions_col = self.db["sessions"]
            self.groups_col = self.db["allowed_groups"]
            self.settings_col = self.db["settings"]
            self.chat_history_col = self.db["chat_history"]
        else:
            self._ensure_json()

    def _ensure_json(self):
        if not os.path.exists(self.json_path):
            with open(self.json_path, "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "sessions": [],
                        "allowed_groups": [],
                        "chat_history": {},
                        "settings": {"auto_chat": config.AUTO_CHAT_DEFAULT},
                    },
                    f,
                    indent=2,
                )

    def _read_json(self) -> Dict[str, Any]:
        self._ensure_json()
        with open(self.json_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if "settings" not in data:
            data["settings"] = {"auto_chat": config.AUTO_CHAT_DEFAULT}
        if "chat_history" not in data:
            data["chat_history"] = {}
        return data

    def _write_json(self, data: Dict[str, Any]):
        with open(self.json_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    # ---------------- SETTINGS ---------------- #

    async def get_auto_chat(self) -> bool:
        if self.use_mongo:
            doc = await self.settings_col.find_one({"key": "auto_chat"})
            if doc is not None:
                return bool(doc.get("value", config.AUTO_CHAT_DEFAULT))
            return config.AUTO_CHAT_DEFAULT
        return bool(self._read_json()["settings"].get("auto_chat", config.AUTO_CHAT_DEFAULT))

    async def set_auto_chat(self, enabled: bool) -> None:
        if self.use_mongo:
            await self.settings_col.update_one(
                {"key": "auto_chat"}, {"$set": {"value": enabled}}, upsert=True
            )
        else:
            data = self._read_json()
            data["settings"]["auto_chat"] = enabled
            self._write_json(data)

    # ---------------- CHAT HISTORY RECORDING ---------------- #

    async def append_chat_message(self, chat_id: int, line: str, max_len: int = 20) -> List[str]:
        """Records every group message permanently in MongoDB/JSON so AI remembers context across restarts."""
        if self.use_mongo:
            await self.chat_history_col.update_one(
                {"chat_id": chat_id},
                {
                    "$push": {
                        "messages": {
                            "$each": [line],
                            "$slice": -max_len,
                        }
                    }
                },
                upsert=True,
            )
            doc = await self.chat_history_col.find_one({"chat_id": chat_id}, {"_id": 0, "messages": 1})
            return doc.get("messages", []) if doc else [line]

        data = self._read_json()
        key = str(chat_id)
        msgs = data["chat_history"].get(key, [])
        msgs.append(line)
        data["chat_history"][key] = msgs[-max_len:]
        self._write_json(data)
        return data["chat_history"][key]

    async def get_chat_history(self, chat_id: int, limit: int = 12) -> List[str]:
        if self.use_mongo:
            doc = await self.chat_history_col.find_one({"chat_id": chat_id}, {"_id": 0, "messages": 1})
            msgs = doc.get("messages", []) if doc else []
            return msgs[-limit:]
        msgs = self._read_json()["chat_history"].get(str(chat_id), [])
        return msgs[-limit:]

    # ---------------- SESSIONS / ACCOUNTS ---------------- #

    async def add_session(
        self,
        user_id: int,
        name: str,
        username: Optional[str],
        string_session: str,
    ) -> None:
        doc = {
            "user_id": user_id,
            "name": name,
            "username": username or "",
            "string_session": string_session,
            "active": True,
        }
        if self.use_mongo:
            await self.sessions_col.update_one(
                {"user_id": user_id}, {"$set": doc}, upsert=True
            )
        else:
            data = self._read_json()
            data["sessions"] = [
                s for s in data["sessions"] if s["user_id"] != user_id
            ]
            data["sessions"].append(doc)
            self._write_json(data)

    async def remove_session(self, user_id: int) -> bool:
        if self.use_mongo:
            res = await self.sessions_col.delete_one({"user_id": user_id})
            return res.deleted_count > 0
        data = self._read_json()
        before = len(data["sessions"])
        data["sessions"] = [
            s for s in data["sessions"] if s["user_id"] != user_id
        ]
        self._write_json(data)
        return len(data["sessions"]) < before

    async def get_sessions(self) -> List[Dict[str, Any]]:
        if self.use_mongo:
            return await self.sessions_col.find({}, {"_id": 0}).to_list(length=500)
        return self._read_json().get("sessions", [])

    # ---------------- ALLOWED GROUPS ---------------- #

    async def allow_group(self, chat_id: int, title: str) -> None:
        doc = {"chat_id": chat_id, "title": title}
        if self.use_mongo:
            await self.groups_col.update_one(
                {"chat_id": chat_id}, {"$set": doc}, upsert=True
            )
        else:
            data = self._read_json()
            data["allowed_groups"] = [
                g for g in data["allowed_groups"] if g["chat_id"] != chat_id
            ]
            data["allowed_groups"].append(doc)
            self._write_json(data)

    async def disallow_group(self, chat_id: int) -> bool:
        if self.use_mongo:
            res = await self.groups_col.delete_one({"chat_id": chat_id})
            return res.deleted_count > 0
        data = self._read_json()
        before = len(data["allowed_groups"])
        data["allowed_groups"] = [
            g for g in data["allowed_groups"] if g["chat_id"] != chat_id
        ]
        self._write_json(data)
        return len(data["allowed_groups"]) < before

    async def get_allowed_groups(self) -> List[Dict[str, Any]]:
        if self.use_mongo:
            return await self.groups_col.find({}, {"_id": 0}).to_list(length=1000)
        return self._read_json().get("allowed_groups", [])


db = Database()
