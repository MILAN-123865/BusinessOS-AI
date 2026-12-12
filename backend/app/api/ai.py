import asyncio
import json
import logging
import uuid
from typing import List, Optional
from datetime import datetime, timezone
from uuid import UUID, uuid4
from pydantic import BaseModel

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.future import select
from sqlalchemy import desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies.database import get_db_session
from app.dependencies.auth import get_current_active_user
from app.models.ai import AIChatSession, AIMessage
from app.models.knowledge import KnowledgeDocument
from app.models.user import User
from app.schemas.ai import (
    AIChatRequest,
    AIChatResponse,
    AIChatResponseEnvelope,
    AIMessageResponse,
    AIMessageListEnvelope,
    AIChatSessionResponse,
    AIChatSessionListEnvelope,
)
from app.services.ai.llm_service import generate_ai_response

logger = logging.getLogger(__name__)

router = APIRouter(tags=["AI Assistant"])


def map_message(msg: AIMessage) -> dict:
    return {
        "id": str(msg.id),
        "role": msg.role,
        "content": msg.content,
        "timestamp": msg.created_at.strftime("%I:%M %p") if msg.created_at else datetime.now().strftime("%I:%M %p")
    }


def map_session(sess: AIChatSession) -> dict:
    return {
        "id": str(sess.id),
        "title": sess.title,
        "createdAt": sess.created_at.isoformat() if sess.created_at else datetime.now().isoformat(),
        "updatedAt": sess.updated_at.isoformat() if sess.updated_at else datetime.now().isoformat()
    }


@router.get("/ai/sessions", response_model=AIChatSessionListEnvelope)
async def list_ai_sessions(
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user)
) -> dict:
    """Retrieve all conversational chat sessions for the logged-in user."""
    result = await db.execute(
        select(AIChatSession)
        .where(AIChatSession.user_id == current_user.id)
        .order_by(AIChatSession.updated_at.desc())
    )
    sessions = result.scalars().all()
    return {
        "success": True,
        "message": "AI Chat sessions retrieved successfully.",
        "data": [map_session(s) for s in sessions],
        "errors": None
    }


@router.get("/ai/chat/{session_id}", response_model=AIMessageListEnvelope)
async def get_ai_chat_history(
    session_id: UUID,
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user)
) -> dict:
    """Retrieve full message history for a given session."""
    result = await db.execute(
        select(AIChatSession).where(
            AIChatSession.id == session_id,
            AIChatSession.user_id == current_user.id
        )
    )
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="AI session not found or unauthorized."
        )

    result_msgs = await db.execute(
        select(AIMessage)
        .where(AIMessage.session_id == session_id)
        .order_by(AIMessage.created_at.asc())
    )
    messages = result_msgs.scalars().all()
    return {
        "success": True,
        "message": "AI messages retrieved successfully.",
        "data": [map_message(m) for m in messages],
        "errors": None
    }


@router.delete("/ai/sessions/{session_id}")
async def delete_ai_session(
    session_id: UUID,
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user)
) -> dict:
    """Delete a conversation session and all its messages."""
    result = await db.execute(
        select(AIChatSession).where(
            AIChatSession.id == session_id,
            AIChatSession.user_id == current_user.id
        )
    )
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="AI session not found."
        )

    await db.delete(session)
    await db.commit()

    return {
        "success": True,
        "message": "AI Chat session deleted successfully.",
        "data": {"sessionId": str(session_id)},
        "errors": None
    }


async def _run_copilot_turn(
    payload: AIChatRequest,
    db: AsyncSession,
    current_user: User,
) -> tuple[UUID, AIMessage]:
    """Shared helper to create/update an AI session, persist user + assistant messages, and return them."""
    session = None
    session_id = None

    if payload.sessionId:
        try:
            parsed_id = UUID(payload.sessionId)
            res = await db.execute(
                select(AIChatSession).where(
                    AIChatSession.id == parsed_id,
                    AIChatSession.user_id == current_user.id
                )
            )
            session = res.scalar_one_or_none()
        except (ValueError, TypeError):
            pass

    if not session:
        session_id = uuid4()
        clean_title = payload.message.strip()
        title = (clean_title[:38] + "...") if len(clean_title) > 38 else clean_title
        session = AIChatSession(
            id=session_id,
            title=title or "New Workspace Conversation",
            user_id=current_user.id
        )
        db.add(session)
        await db.flush()
    else:
        session.updated_at = datetime.now(timezone.utc)
        session_id = session.id

    user_msg = AIMessage(
        id=uuid4(),
        session_id=session_id,
        role="user",
        content=payload.message
    )
    db.add(user_msg)
    await db.flush()

    history_res = await db.execute(
        select(AIMessage)
        .where(AIMessage.session_id == session_id)
        .order_by(AIMessage.created_at.desc())
        .limit(10)
    )
    history_records = list(reversed(history_res.scalars().all()))
    formatted_messages = [
        {"role": m.role, "content": m.content}
        for m in history_records
    ]

    try:
        reply_content = await generate_ai_response(
            messages=formatted_messages,
            db=db,
            user_message=payload.message
        )
    except Exception as e:
        logger.error(f"Error during AI response generation: {e}", exc_info=True)
        reply_content = f"⚠️ An unexpected error occurred while processing your request: {str(e)}"

    asst_msg = AIMessage(
        id=uuid4(),
        session_id=session_id,
        role="assistant",
        content=reply_content
    )
    db.add(asst_msg)
    await db.commit()
    await db.refresh(asst_msg)
    return session_id, asst_msg


@router.post("/ai/chat", response_model=AIChatResponseEnvelope)
async def send_ai_chat_message(
    payload: AIChatRequest,
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user)
) -> dict:
    """Send a prompt to the AI Copilot with multi-turn history and smart tool calling."""
    session_id, asst_msg = await _run_copilot_turn(payload, db, current_user)
    return {
        "success": True,
        "message": "AI assistant response generated successfully.",
        "data": {
            "message": map_message(asst_msg),
            "sessionId": str(session_id)
        },
        "errors": None
    }


@router.post("/ai/chat/stream")
async def stream_ai_chat_message(
    payload: AIChatRequest,
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user)
):
    """Stream AI Copilot response over Server-Sent Events (SSE) while persisting chat history."""
    session_id, asst_msg = await _run_copilot_turn(payload, db, current_user)
    full_text = asst_msg.content or ""
    mapped = map_message(asst_msg)

    async def event_stream():
        yield f"data: {json.dumps({'type': 'session', 'sessionId': str(session_id)})}\n\n"
        chunk_size = 24
        for i in range(0, len(full_text), chunk_size):
            delta = full_text[i:i + chunk_size]
            yield f"data: {json.dumps({'type': 'delta', 'content': delta})}\n\n"
            await asyncio.sleep(0.01)
        yield f"data: {json.dumps({'type': 'done', 'sessionId': str(session_id), 'message': mapped})}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        },
    )


def _serialize_knowledge_doc(doc: KnowledgeDocument) -> dict:
    return {
        "id": doc.id,
        "title": doc.title,
        "category": doc.category,
        "summary": doc.summary,
        "content": doc.content,
        "tags": doc.tags or [],
        "version": doc.version or "v1.0",
        "updatedAt": doc.updated_at_label or (doc.updated_at.date().isoformat() if doc.updated_at else "Recent"),
    }


async def _ensure_org_knowledge_docs(db: AsyncSession, organization_id: UUID) -> List[KnowledgeDocument]:
    from app.services.ai.rag_service import DEFAULT_ENTERPRISE_KNOWLEDGE_DOCS

    res = await db.execute(
        select(KnowledgeDocument)
        .where(KnowledgeDocument.organization_id == organization_id)
        .order_by(KnowledgeDocument.created_at.asc())
    )
    docs = list(res.scalars().all())
    existing_titles = {d.title for d in docs}

    prefix = ""
    taken = (await db.execute(select(KnowledgeDocument.id).where(KnowledgeDocument.id == "kb_sec_01"))).scalar_one_or_none()
    if taken:
        prefix = f"{str(organization_id)[:8]}_"

    added = False
    for item in DEFAULT_ENTERPRISE_KNOWLEDGE_DOCS:
        if item["title"] in existing_titles:
            continue
        candidate_id = f"{prefix}{item['id']}"
        id_hit = (await db.execute(select(KnowledgeDocument.id).where(KnowledgeDocument.id == candidate_id))).scalar_one_or_none()
        if id_hit:
            candidate_id = f"{str(organization_id)[:8]}_{item['id']}"
        row = KnowledgeDocument(
            id=candidate_id,
            organization_id=organization_id,
            title=item["title"],
            category=item["category"],
            summary=item["summary"],
            content=item["content"],
            tags=item.get("tags", []),
            version=item.get("version", "v1.0"),
            updated_at_label=item.get("updatedAt", "2026-09-12"),
        )
        db.add(row)
        docs.append(row)
        added = True

    if added:
        await db.commit()
        for row in docs:
            await db.refresh(row)
    return docs


class RAGSearchRequest(BaseModel):
    query: str
    category: Optional[str] = None
    top_k: int = 3


class RAGIndexRequest(BaseModel):
    id: str
    title: str
    category: str
    content: str
    summary: Optional[str] = None
    tags: Optional[List[str]] = None


@router.get("/rag/documents")
async def rag_list_documents_endpoint(
    category: Optional[str] = None,
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user)
):
    """List all persisted enterprise documents & policies for the active organization."""
    rows = await _ensure_org_knowledge_docs(db, current_user.organization_id)
    docs = [_serialize_knowledge_doc(r) for r in rows]
    if category and category != "ALL":
        docs = [d for d in docs if d["category"] == category]
    return {
        "success": True,
        "data": {
            "documents": docs,
            "total": len(docs)
        }
    }


@router.post("/rag/search")
async def rag_search_endpoint(
    payload: RAGSearchRequest,
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user)
):
    """Semantic RAG search over persisted corporate documents & knowledge base."""
    from app.services.ai.rag_service import rag_service
    rows = await _ensure_org_knowledge_docs(db, current_user.organization_id)
    corpus = [_serialize_knowledge_doc(r) for r in rows]
    results = rag_service.score_corpus(corpus, query=payload.query, top_k=payload.top_k, category=payload.category)
    return {
        "success": True,
        "data": {
            "query": payload.query,
            "results": results,
            "total": len(results)
        }
    }


@router.post("/rag/index")
async def rag_index_endpoint(
    payload: RAGIndexRequest,
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user)
):
    """Persist and index a new document into the enterprise knowledge base."""
    from app.services.ai.rag_service import rag_service

    await _ensure_org_knowledge_docs(db, current_user.organization_id)

    clean_id = payload.id.strip() or f"kb_{uuid4().hex[:8]}"
    existing = (
        await db.execute(
            select(KnowledgeDocument).where(
                KnowledgeDocument.id == clean_id,
                KnowledgeDocument.organization_id == current_user.organization_id,
            )
        )
    ).scalar_one_or_none()

    summary_val = (payload.summary or "").strip() or (payload.content[:150] + "...")
    today_str = datetime.now(timezone.utc).date().isoformat()

    if existing:
        existing.title = payload.title.strip()
        existing.category = payload.category.strip()
        existing.content = payload.content
        existing.summary = summary_val
        existing.tags = payload.tags or []
        existing.updated_at_label = today_str
        row = existing
    else:
        # Ensure globally unique PK if another org already owns clean_id
        global_hit = (await db.execute(select(KnowledgeDocument.id).where(KnowledgeDocument.id == clean_id))).scalar_one_or_none()
        doc_pk = f"{str(current_user.organization_id)[:8]}_{clean_id}" if global_hit else clean_id
        row = KnowledgeDocument(
            id=doc_pk,
            organization_id=current_user.organization_id,
            title=payload.title.strip(),
            category=payload.category.strip(),
            summary=summary_val,
            content=payload.content,
            tags=payload.tags or [],
            version="v1.0",
            updated_at_label=today_str,
        )
        db.add(row)

    await db.commit()
    await db.refresh(row)

    # Also keep in-memory tool corpus synced
    rag_service.add_document(
        doc_id=row.id,
        title=row.title,
        category=row.category,
        content=row.content,
        summary=row.summary,
        tags=row.tags or [],
    )
    return {
        "success": True,
        "message": "Document successfully indexed and persisted in RAG knowledge base.",
        "data": _serialize_knowledge_doc(row)
    }

