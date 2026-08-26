from datetime import datetime
from fastapi import APIRouter, HTTPException, Query
from typing import Optional
from app.database.mongodb import get_db
from app.models.chat import ChatRequest, ChatSessionCreate
from app.schemas.api import api_response
from app.chat.ai_engine import AIEngine

router = APIRouter(prefix="/chat", tags=["AI Chat"])
ai_engine = AIEngine()


@router.post("/sessions")
async def create_session(data: ChatSessionCreate):
    db = get_db()
    session = {
        "project_id": data.project_id,
        "title": data.title or "New Conversation",
        "message_count": 0,
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow(),
    }
    result = await db.chat_sessions.insert_one(session)
    session["id"] = str(result.inserted_id)
    return api_response(data=session)


@router.get("/sessions")
async def list_sessions(project_id: str = Query(...)):
    db = get_db()
    sessions = []
    cursor = db.chat_sessions.find({"project_id": project_id}).sort("updated_at", -1)
    async for doc in cursor:
        doc["id"] = str(doc["_id"])
        sessions.append(doc)
    return api_response(data=sessions)


@router.get("/sessions/{session_id}")
async def get_session(session_id: str):
    db = get_db()
    from bson.objectid import ObjectId

    session = await db.chat_sessions.find_one({"_id": ObjectId(session_id)})
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    session["id"] = str(session["_id"])
    return api_response(data=session)


@router.delete("/sessions/{session_id}")
async def delete_session(session_id: str):
    db = get_db()
    from bson.objectid import ObjectId

    await db.chat_sessions.delete_one({"_id": ObjectId(session_id)})
    await db.messages.delete_many({"session_id": session_id})
    return api_response(message="Session deleted")


@router.get("/sessions/{session_id}/messages")
async def get_messages(session_id: str):
    db = get_db()
    messages = []
    cursor = db.messages.find({"session_id": session_id}).sort("created_at", 1)
    async for doc in cursor:
        doc["id"] = str(doc["_id"])
        messages.append(doc)
    return api_response(data=messages)


@router.post("")
async def chat(data: ChatRequest):
    if not data.session_id:
        db = get_db()
        session = {
            "project_id": data.project_id,
            "title": data.message[:50],
            "message_count": 0,
            "created_at": datetime.utcnow(),
            "updated_at": datetime.utcnow(),
        }
        result = await db.chat_sessions.insert_one(session)
        data.session_id = str(result.inserted_id)

    result = await ai_engine.chat(
        message=data.message,
        project_id=data.project_id,
        session_id=data.session_id,
        model=data.model,
        temperature=data.temperature or 0.7,
    )

    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])

    db = get_db()
    await db.chat_sessions.update_one(
        {"_id": __import__("bson").objectid.ObjectId(data.session_id)},
        {"$inc": {"message_count": 2}, "$set": {"updated_at": datetime.utcnow()}},
    )

    return api_response(
        data={
            "session_id": data.session_id,
            "message": result["response"],
            "sources": result.get("sources", []),
            "confidence": result.get("confidence", "medium"),
        }
    )
