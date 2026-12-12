from datetime import datetime, timezone
from typing import Dict, List, Optional, Set
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect, status
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.config.database import AsyncSessionFactory
from app.core.security import InvalidTokenError, decode_token
from app.dependencies.auth import get_current_active_user
from app.dependencies.database import get_db_session
from app.models.chat import (
    ChatChannel,
    ChatMessage,
    ChatMessageReaction,
    ChatParticipant,
)
from app.models.user import User

router = APIRouter(tags=["Team Chat"])


class _ChatConnectionManager:
    """In-memory WebSocket connection registry scoped by chat channel ID."""

    def __init__(self) -> None:
        self._channels: Dict[str, Set[WebSocket]] = {}

    async def connect(self, channel_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        self._channels.setdefault(channel_id, set()).add(websocket)

    def disconnect(self, channel_id: str, websocket: WebSocket) -> None:
        sockets = self._channels.get(channel_id)
        if not sockets:
            return
        sockets.discard(websocket)
        if not sockets:
            self._channels.pop(channel_id, None)

    async def broadcast(self, channel_id: str, payload: dict) -> None:
        sockets = list(self._channels.get(channel_id, ()))
        for ws in sockets:
            try:
                await ws.send_json(payload)
            except Exception:
                self.disconnect(channel_id, ws)


_chat_manager = _ChatConnectionManager()


class CreateChannelRequest(BaseModel):
    name: Optional[str] = None
    type: str = Field(default="group", pattern="^(direct|group|department|project)$")
    participant_ids: List[str] = []


class SendMessageRequest(BaseModel):
    content: str = Field(..., min_length=1)
    type: str = "text"
    file_url: Optional[str] = None
    file_name: Optional[str] = None
    file_size: Optional[int] = None
    reply_to_id: Optional[str] = None
    mentions: List[str] = []


class UpdateMessageRequest(BaseModel):
    content: str = Field(..., min_length=1)


class ReactionRequest(BaseModel):
    emoji: str = Field(..., min_length=1, max_length=32)


def _serialize_user(user: Optional[User]) -> dict:
    if not user:
        return {
            "id": "",
            "first_name": "Unknown",
            "last_name": "User",
            "avatar_url": None,
            "is_online": False,
        }
    return {
        "id": str(user.id),
        "first_name": user.first_name or "",
        "last_name": user.last_name or "",
        "avatar_url": user.avatar_url,
        "is_online": bool(user.is_active),
    }


def _serialize_reactions(reactions: List[ChatMessageReaction]) -> List[dict]:
    grouped: dict[str, List[str]] = {}
    for r in reactions or []:
        grouped.setdefault(r.emoji, []).append(str(r.user_id))
    return [
        {"emoji": emoji, "user_ids": user_ids, "count": len(user_ids)}
        for emoji, user_ids in grouped.items()
    ]


def _serialize_message(msg: ChatMessage) -> dict:
    return {
        "id": str(msg.id),
        "channel_id": str(msg.channel_id),
        "sender_id": str(msg.sender_id),
        "sender": _serialize_user(msg.sender),
        "type": msg.type,
        "content": msg.content,
        "file_url": msg.file_url,
        "file_name": msg.file_name,
        "file_size": msg.file_size,
        "is_edited": bool(msg.is_edited),
        "is_deleted": bool(msg.is_deleted),
        "reactions": _serialize_reactions(msg.reactions),
        "reply_to_id": str(msg.reply_to_id) if msg.reply_to_id else None,
        "mentions": msg.mentions or [],
        "read_by": msg.read_by or [],
        "created_at": msg.created_at.isoformat() if msg.created_at else datetime.now(timezone.utc).isoformat(),
        "updated_at": msg.updated_at.isoformat() if msg.updated_at else datetime.now(timezone.utc).isoformat(),
    }


def _serialize_channel(
    channel: ChatChannel,
    current_user_id: UUID,
    last_message: Optional[ChatMessage] = None,
) -> dict:
    participants = []
    unread_count = 0
    for part in channel.participants or []:
        if part.user:
            participants.append(_serialize_user(part.user))
        if part.user_id == current_user_id:
            unread_count = part.unread_count or 0

    return {
        "id": str(channel.id),
        "name": channel.name,
        "type": channel.type,
        "participants": participants,
        "last_message": _serialize_message(last_message) if last_message else None,
        "unread_count": unread_count,
        "created_at": channel.created_at.isoformat() if channel.created_at else datetime.now(timezone.utc).isoformat(),
        "updated_at": channel.updated_at.isoformat() if channel.updated_at else datetime.now(timezone.utc).isoformat(),
    }


async def _bootstrap_org_channels(db: AsyncSession, current_user: User) -> List[ChatChannel]:
    """Ensure the organization has starter channels when accessed for the first time."""
    users_res = await db.execute(
        select(User)
        .where(User.organization_id == current_user.organization_id, User.is_active == True)
        .limit(10)
    )
    org_users = list(users_res.scalars().all())
    if current_user.id not in [u.id for u in org_users]:
        org_users.append(current_user)

    starter_specs = [
        ("General Workspace", "group", "Welcome to BusinessOS Team Chat! Use this channel for company-wide updates."),
        ("Engineering & Ops", "department", "Engineering sync channel for deployments, incidents, and release milestones."),
        ("Q4 Launch Initiative", "project", "Cross-functional project room for Q4 goals and deliverable reviews."),
    ]

    created_channels: List[ChatChannel] = []
    for name, ctype, intro_msg in starter_specs:
        channel = ChatChannel(
            organization_id=current_user.organization_id,
            name=name,
            type=ctype,
        )
        db.add(channel)
        await db.flush()

        for u in org_users:
            db.add(
                ChatParticipant(
                    channel_id=channel.id,
                    user_id=u.id,
                    unread_count=0,
                )
            )

        db.add(
            ChatMessage(
                channel_id=channel.id,
                sender_id=current_user.id,
                type="text",
                content=intro_msg,
                read_by=[str(current_user.id)],
            )
        )
        created_channels.append(channel)

    await db.commit()
    for ch in created_channels:
        await db.refresh(ch)
    return created_channels


@router.get("/chats")
async def list_chat_channels(
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user),
) -> dict:
    """List all chat channels accessible to the current user."""
    res = await db.execute(
        select(ChatChannel)
        .where(ChatChannel.organization_id == current_user.organization_id)
        .order_by(desc(ChatChannel.updated_at))
    )
    channels = list(res.scalars().all())

    if not channels:
        channels = await _bootstrap_org_channels(db, current_user)

    visible_channels: List[dict] = []
    for ch in channels:
        participant_ids = {p.user_id for p in (ch.participants or [])}
        if ch.type == "direct" and current_user.id not in participant_ids:
            continue

        last_msg_res = await db.execute(
            select(ChatMessage)
            .where(ChatMessage.channel_id == ch.id)
            .order_by(desc(ChatMessage.created_at))
            .limit(1)
        )
        last_msg = last_msg_res.scalar_one_or_none()
        visible_channels.append(_serialize_channel(ch, current_user.id, last_msg))

    return {
        "success": True,
        "message": "Chat channels retrieved successfully.",
        "data": {"channels": visible_channels},
        "errors": None,
    }


@router.post("/chats", status_code=status.HTTP_201_CREATED)
async def create_chat_channel(
    payload: CreateChannelRequest,
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user),
) -> dict:
    """Create a new chat channel or direct message conversation."""
    if payload.type != "direct" and not (payload.name and payload.name.strip()):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Channel name is required for group, department, and project channels.",
        )

    channel = ChatChannel(
        organization_id=current_user.organization_id,
        name=payload.name.strip() if payload.name else None,
        type=payload.type,
    )
    db.add(channel)
    await db.flush()

    member_ids = {current_user.id}
    for raw_id in payload.participant_ids:
        try:
            member_ids.add(UUID(raw_id))
        except ValueError:
            continue

    for uid in member_ids:
        user_exists = (
            await db.execute(
                select(User.id).where(
                    User.id == uid,
                    User.organization_id == current_user.organization_id,
                )
            )
        ).scalar_one_or_none()
        if user_exists:
            db.add(ChatParticipant(channel_id=channel.id, user_id=uid, unread_count=0))

    await db.commit()
    await db.refresh(channel)

    return {
        "success": True,
        "message": "Chat channel created successfully.",
        "data": _serialize_channel(channel, current_user.id, None),
        "errors": None,
    }


async def _get_channel_or_404(
    db: AsyncSession,
    channel_id: UUID,
    organization_id: UUID,
) -> ChatChannel:
    res = await db.execute(
        select(ChatChannel).where(
            ChatChannel.id == channel_id,
            ChatChannel.organization_id == organization_id,
        )
    )
    channel = res.scalar_one_or_none()
    if not channel:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chat channel not found.",
        )
    return channel


@router.get("/chats/{channel_id}/messages")
async def list_channel_messages(
    channel_id: UUID,
    cursor: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user),
) -> dict:
    """Retrieve messages for a channel in chronological order."""
    channel = await _get_channel_or_404(db, channel_id, current_user.organization_id)

    # Clear unread badge for current user
    for part in channel.participants or []:
        if part.user_id == current_user.id and part.unread_count != 0:
            part.unread_count = 0
            db.add(part)

    query = select(ChatMessage).where(ChatMessage.channel_id == channel_id)
    if cursor:
        try:
            cursor_dt = datetime.fromisoformat(cursor)
            query = query.where(ChatMessage.created_at < cursor_dt)
        except ValueError:
            pass

    res = await db.execute(
        query.order_by(desc(ChatMessage.created_at)).limit(limit + 1)
    )
    rows = list(res.scalars().all())

    has_more = len(rows) > limit
    rows = rows[:limit]
    rows.reverse()  # Chronological oldest -> newest for chat display

    next_cursor = rows[0].created_at.isoformat() if has_more and rows else None
    await db.commit()

    return {
        "success": True,
        "message": "Messages retrieved successfully.",
        "data": {
            "messages": [_serialize_message(m) for m in rows],
            "next_cursor": next_cursor,
        },
        "errors": None,
    }


@router.post("/chats/{channel_id}/messages", status_code=status.HTTP_201_CREATED)
async def send_channel_message(
    channel_id: UUID,
    payload: SendMessageRequest,
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user),
) -> dict:
    """Send a new message to a team chat channel."""
    channel = await _get_channel_or_404(db, channel_id, current_user.organization_id)

    reply_uuid: Optional[UUID] = None
    if payload.reply_to_id:
        try:
            reply_uuid = UUID(payload.reply_to_id)
        except ValueError:
            reply_uuid = None

    msg = ChatMessage(
        channel_id=channel_id,
        sender_id=current_user.id,
        type=payload.type,
        content=payload.content.strip(),
        file_url=payload.file_url,
        file_name=payload.file_name,
        file_size=payload.file_size,
        reply_to_id=reply_uuid,
        mentions=payload.mentions,
        read_by=[str(current_user.id)],
    )
    db.add(msg)

    # Ensure sender is tracked as participant & increment unread count for others
    participant_found = False
    for part in channel.participants or []:
        if part.user_id == current_user.id:
            participant_found = True
            part.unread_count = 0
        else:
            part.unread_count = (part.unread_count or 0) + 1
        db.add(part)

    if not participant_found:
        db.add(ChatParticipant(channel_id=channel_id, user_id=current_user.id, unread_count=0))

    channel.updated_at = datetime.now(timezone.utc)
    db.add(channel)

    await db.commit()
    await db.refresh(msg)

    serialized = _serialize_message(msg)
    await _chat_manager.broadcast(
        str(channel_id),
        {"event": "message.created", "channel_id": str(channel_id), "message": serialized},
    )

    return {
        "success": True,
        "message": "Message sent successfully.",
        "data": serialized,
        "errors": None,
    }


@router.patch("/messages/{message_id}")
async def update_chat_message(
    message_id: UUID,
    payload: UpdateMessageRequest,
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user),
) -> dict:
    """Edit an existing chat message authored by the current user."""
    res = await db.execute(select(ChatMessage).where(ChatMessage.id == message_id))
    msg = res.scalar_one_or_none()
    if not msg:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found.")
    if msg.sender_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You can only edit your own messages.")

    msg.content = payload.content.strip()
    msg.is_edited = True
    msg.updated_at = datetime.now(timezone.utc)
    db.add(msg)
    await db.commit()
    await db.refresh(msg)

    serialized = _serialize_message(msg)
    await _chat_manager.broadcast(
        str(msg.channel_id),
        {"event": "message.updated", "channel_id": str(msg.channel_id), "message": serialized},
    )

    return {
        "success": True,
        "message": "Message updated successfully.",
        "data": serialized,
        "errors": None,
    }


@router.delete("/messages/{message_id}")
async def delete_chat_message(
    message_id: UUID,
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user),
) -> dict:
    """Soft-delete a chat message."""
    res = await db.execute(select(ChatMessage).where(ChatMessage.id == message_id))
    msg = res.scalar_one_or_none()
    if not msg:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found.")
    if msg.sender_id != current_user.id and not current_user.is_superuser:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to delete this message.")

    msg.is_deleted = True
    msg.content = "This message was deleted."
    msg.updated_at = datetime.now(timezone.utc)
    db.add(msg)
    await db.commit()

    await _chat_manager.broadcast(
        str(msg.channel_id),
        {"event": "message.deleted", "channel_id": str(msg.channel_id), "message_id": str(msg.id)},
    )

    return {
        "success": True,
        "message": "Message deleted successfully.",
        "data": None,
        "errors": None,
    }


@router.post("/messages/{message_id}/reactions")
async def toggle_message_reaction(
    message_id: UUID,
    payload: ReactionRequest,
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user),
) -> dict:
    """Toggle an emoji reaction on a chat message."""
    msg_res = await db.execute(select(ChatMessage).where(ChatMessage.id == message_id))
    msg = msg_res.scalar_one_or_none()
    if not msg:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found.")

    existing_res = await db.execute(
        select(ChatMessageReaction).where(
            ChatMessageReaction.message_id == message_id,
            ChatMessageReaction.user_id == current_user.id,
            ChatMessageReaction.emoji == payload.emoji,
        )
    )
    existing = existing_res.scalar_one_or_none()

    if existing:
        await db.delete(existing)
    else:
        db.add(
            ChatMessageReaction(
                message_id=message_id,
                user_id=current_user.id,
                emoji=payload.emoji,
            )
        )

    await db.commit()
    await db.refresh(msg)

    serialized = _serialize_message(msg)
    await _chat_manager.broadcast(
        str(msg.channel_id),
        {"event": "reaction.updated", "channel_id": str(msg.channel_id), "message": serialized},
    )

    return {
        "success": True,
        "message": "Reaction updated successfully.",
        "data": serialized,
        "errors": None,
    }


@router.websocket("/chats/{channel_id}/ws")
async def chat_channel_websocket(
    websocket: WebSocket,
    channel_id: UUID,
    token: Optional[str] = Query(default=None),
) -> None:
    """Real-time WebSocket stream for channel message, edit, delete, reaction, and typing events."""
    auth_token = token
    if not auth_token:
        auth_header = websocket.headers.get("authorization", "")
        if auth_header.lower().startswith("bearer "):
            auth_token = auth_header.split(" ", 1)[1].strip()

    if not auth_token:
        await websocket.close(code=4401)
        return

    try:
        payload = decode_token(auth_token)
        email = payload.get("sub")
        if not email:
            await websocket.close(code=4401)
            return
    except InvalidTokenError:
        await websocket.close(code=4401)
        return

    async with AsyncSessionFactory() as db:
        user_res = await db.execute(
            select(User).where(User.email == email, User.is_active == True)
        )
        user = user_res.scalar_one_or_none()
        if not user:
            await websocket.close(code=4401)
            return

        ch_res = await db.execute(
            select(ChatChannel).where(
                ChatChannel.id == channel_id,
                ChatChannel.organization_id == user.organization_id,
            )
        )
        channel = ch_res.scalar_one_or_none()
        if not channel:
            await websocket.close(code=4404)
            return

        user_id_str = str(user.id)
        user_name = f"{user.first_name or ''} {user.last_name or ''}".strip() or user.email

    channel_key = str(channel_id)
    await _chat_manager.connect(channel_key, websocket)
    await websocket.send_json({"event": "connected", "channel_id": channel_key})

    try:
        while True:
            data = await websocket.receive_json()
            event_type = (data or {}).get("event")
            if event_type == "ping":
                await websocket.send_json({"event": "pong"})
            elif event_type == "typing":
                await _chat_manager.broadcast(
                    channel_key,
                    {
                        "event": "typing",
                        "channel_id": channel_key,
                        "user_id": user_id_str,
                        "user_name": user_name,
                    },
                )
    except WebSocketDisconnect:
        _chat_manager.disconnect(channel_key, websocket)
    except Exception:
        _chat_manager.disconnect(channel_key, websocket)
