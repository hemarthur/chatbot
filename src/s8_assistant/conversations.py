from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class ConversationStore:
    def __init__(self, directory: Path):
        self.directory = directory
        self.directory.mkdir(parents=True, exist_ok=True)

    def create(self) -> str:
        conversation_id = f"{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:8]}"
        self.save(conversation_id, [])
        return conversation_id

    def save(self, conversation_id: str, messages: list[dict]) -> None:
        safe_id = "".join(char for char in conversation_id if char.isalnum() or char in "-_")
        destination = self.directory / f"{safe_id}.json"
        created_at = datetime.now(timezone.utc).isoformat()
        if destination.exists():
            try:
                existing = json.loads(destination.read_text(encoding="utf-8"))
                created_at = existing.get("created_at", existing.get("updated_at", created_at))
            except (json.JSONDecodeError, OSError):
                pass
        payload = {
            "id": safe_id,
            "created_at": created_at,
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "messages": messages,
        }
        temporary = self.directory / f"{safe_id}.json.tmp"
        temporary.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        temporary.replace(destination)

    def load(self, conversation_id: str) -> list[dict]:
        safe_id = "".join(char for char in conversation_id if char.isalnum() or char in "-_")
        path = self.directory / f"{safe_id}.json"
        if not path.exists():
            return []
        try:
            return json.loads(path.read_text(encoding="utf-8")).get("messages", [])
        except (json.JSONDecodeError, OSError):
            return []

    def summaries(self) -> list[dict[str, Any]]:
        """Return local conversations, most recently updated first."""
        summaries: list[dict[str, Any]] = []
        for path in self.directory.glob("*.json"):
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                continue
            messages = payload.get("messages", [])
            first_question = next(
                (
                    str(message.get("content", "")).strip()
                    for message in messages
                    if message.get("role") == "user" and message.get("content")
                ),
                "Nouvelle conversation",
            )
            summaries.append(
                {
                    "id": payload.get("id", path.stem),
                    "title": first_question,
                    "updated_at": payload.get("updated_at", ""),
                    "message_count": len(messages),
                }
            )
        return sorted(
            summaries,
            key=lambda item: (item["updated_at"], item["id"]),
            reverse=True,
        )
