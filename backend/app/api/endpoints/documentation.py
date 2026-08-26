from datetime import datetime
from fastapi import APIRouter, HTTPException, Query
from app.database.mongodb import get_db
from app.schemas.api import api_response
from app.chat.ai_engine import AIEngine

router = APIRouter(prefix="/documentation", tags=["Documentation"])
ai_engine = AIEngine()


@router.post("/generate/{project_id}")
async def generate_documentation(project_id: str, doc_type: str = Query("full")):
    content = await ai_engine.generate_documentation(project_id, doc_type)

    db = get_db()
    await db.documentation.update_one(
        {"project_id": project_id, "type": doc_type},
        {
            "$set": {
                "project_id": project_id,
                "type": doc_type,
                "content": content,
                "updated_at": datetime.utcnow(),
            }
        },
        upsert=True,
    )

    return api_response(data={"content": content, "type": doc_type})


@router.get("/{project_id}")
async def get_documentation(project_id: str):
    db = get_db()
    docs = []
    cursor = db.documentation.find({"project_id": project_id})
    async for doc in cursor:
        doc["id"] = str(doc["_id"])
        docs.append(doc)
    return api_response(data=docs)
