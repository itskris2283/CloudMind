from fastapi import APIRouter, HTTPException, Query
from typing import Optional
from app.database.mongodb import get_db
from app.schemas.api import api_response, paginated_response
from app.graph.knowledge_graph import KnowledgeGraphEngine
from app.graph.graph_builder import GraphBuilder

router = APIRouter(prefix="/resources", tags=["Resources"])


@router.get("")
async def list_resources(
    project_id: str = Query(...),
    type: Optional[str] = None,
    page: int = 1,
    page_size: int = 50,
):
    db = get_db()
    query = {"project_id": project_id}
    if type:
        query["type"] = type

    total = await db.resources.count_documents(query)
    cursor = db.resources.find(query).skip((page - 1) * page_size).limit(page_size)
    resources = []
    async for doc in cursor:
        doc["id"] = str(doc["_id"])
        resources.append(doc)

    return paginated_response(
        data=resources, total=total, page=page, page_size=page_size
    )


@router.get("/types")
async def get_resource_types(project_id: str = Query(...)):
    db = get_db()
    pipeline = [
        {"$match": {"project_id": project_id}},
        {"$group": {"_id": "$type", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
    ]
    types = []
    async for doc in db.resources.aggregate(pipeline):
        types.append({"type": doc["_id"], "count": doc["count"]})
    return api_response(data=types)


@router.get("/{resource_id}")
async def get_resource(resource_id: str):
    db = get_db()
    from bson.objectid import ObjectId

    doc = await db.resources.find_one({"_id": ObjectId(resource_id)})
    if not doc:
        raise HTTPException(status_code=404, detail="Resource not found")
    doc["id"] = str(doc["_id"])
    return api_response(data=doc)


@router.get("/{resource_id}/relationships")
async def get_resource_relationships(resource_id: str):
    db = get_db()
    from bson.objectid import ObjectId

    doc = await db.resources.find_one({"_id": ObjectId(resource_id)})
    if not doc:
        raise HTTPException(status_code=404, detail="Resource not found")

    name = doc.get("name", "")
    project_id = doc.get("project_id", "")

    dependencies = await db.relationships.find(
        {"project_id": project_id, "source": name}
    ).to_list(100)

    consumers = await db.relationships.find(
        {"project_id": project_id, "target": name}
    ).to_list(100)

    return api_response(
        data={
            "dependencies": [
                {
                    "target": r["target"],
                    "relationship": r["relationship"],
                    "confidence": r.get("confidence", 1.0),
                }
                for r in dependencies
            ],
            "consumers": [
                {
                    "source": r["source"],
                    "relationship": r["relationship"],
                    "confidence": r.get("confidence", 1.0),
                }
                for r in consumers
            ],
        }
    )
