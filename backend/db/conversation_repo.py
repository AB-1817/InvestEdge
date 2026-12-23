"""Per-user chat history. Ownership is enforced here: another user's id is indistinguishable from unknown."""
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError

from db.models import Conversation, Message
from db.session import session_scope

MAX_HISTORY_MESSAGES = 20
MAX_CONVERSATIONS_PER_USER = 200


class ConversationRepository:
    @staticmethod
    async def get(conversation_id: str, user_id: str) -> Optional[List[Dict[str, str]]]:
        """[] if the conversation does not exist yet; None if it belongs to someone else."""
        async with session_scope() as s:
            conv = await s.get(Conversation, conversation_id)
            if conv is None:
                return []
            if conv.user_id != user_id:
                return None
            rows = (await s.execute(select(Message).where(Message.conversation_id == conversation_id)
                                    .order_by(Message.id.desc()).limit(MAX_HISTORY_MESSAGES))).scalars().all()
        return [{"role": m.role, "content": m.content} for m in reversed(rows)]

    @staticmethod
    async def append(conversation_id: str, user_id: str, messages: List[Dict[str, str]]) -> bool:
        """Append messages; creates the conversation on first use. False if owned by another user."""
        async with session_scope() as s:
            conv = await s.get(Conversation, conversation_id)
            if conv is None:
                try:
                    async with s.begin_nested():
                        s.add(Conversation(id=conversation_id, user_id=user_id))
                        await s.flush()
                except IntegrityError:        # lost a creation race; re-read to check ownership
                    conv = await s.get(Conversation, conversation_id)
            if conv is not None and conv.user_id != user_id:
                return False
            for m in messages:
                s.add(Message(conversation_id=conversation_id, role=m["role"], content=m["content"]))
            await s.execute(update(Conversation).where(Conversation.id == conversation_id)
                            .values(updated_at=datetime.now(timezone.utc)))
            await ConversationRepository._trim(s, user_id)
        return True

    @staticmethod
    async def _trim(s: Any, user_id: str) -> None:
        n = (await s.execute(select(func.count()).select_from(Conversation)
                             .where(Conversation.user_id == user_id))).scalar_one()
        if n > MAX_CONVERSATIONS_PER_USER:
            old = (await s.execute(select(Conversation.id).where(Conversation.user_id == user_id)
                                   .order_by(Conversation.updated_at.asc()).limit(n - MAX_CONVERSATIONS_PER_USER))).scalars().all()
            await s.execute(delete(Conversation).where(Conversation.id.in_(old)))
