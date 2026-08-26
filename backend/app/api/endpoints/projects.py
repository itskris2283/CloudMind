from datetime import datetime
from fastapi import APIRouter, HTTPException, UploadFile, File, Form
from typing import Optional, List
from app.database.mongodb import get_db
from app.models.project import (
    ProjectCreate,
    ProjectResponse,
    ProjectType,
    ProjectStatus,
)
from app.schemas.api import api_response, paginated_response
from app.parser.base.parser_orchestrator import ParserOrchestrator
from app.services.infrastructure_service import InfrastructureService

router = APIRouter(prefix="/projects", tags=["Projects"])
infra_service = InfrastructureService()


@router.post("")
async def create_project(data: ProjectCreate):
    db = get_db()
    project = {
        "name": data.name,
        "description": data.description or "",
        "project_type": ProjectType.UNKNOWN.value,
        "status": ProjectStatus.UPLOADING.value,
        "user_id": "default",
        "resource_count": 0,
        "file_count": 0,
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow(),
    }
    result = await db.projects.insert_one(project)
    project["id"] = str(result.inserted_id)
    return api_response(data=project)


@router.get("")
async def list_projects(page: int = 1, page_size: int = 20):
    db = get_db()
    total = await db.projects.count_documents({})
    cursor = (
        db.projects.find()
        .sort("created_at", -1)
        .skip((page - 1) * page_size)
        .limit(page_size)
    )
    projects = []
    async for doc in cursor:
        doc["id"] = str(doc["_id"])
        projects.append(doc)
    return paginated_response(
        data=projects, total=total, page=page, page_size=page_size
    )


@router.get("/{project_id}")
async def get_project(project_id: str):
    db = get_db()
    from bson.objectid import ObjectId

    project = await db.projects.find_one({"_id": ObjectId(project_id)})
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    project["id"] = str(project["_id"])
    return api_response(data=project)


@router.delete("/{project_id}")
async def delete_project(project_id: str):
    db = get_db()
    from bson.objectid import ObjectId

    oid = ObjectId(project_id)

    await db.projects.delete_one({"_id": oid})
    await db.resources.delete_many({"project_id": project_id})
    await db.relationships.delete_many({"project_id": project_id})
    await db.knowledge_graph.delete_many({"project_id": project_id})
    await db.security_analysis.delete_many({"project_id": project_id})
    await db.dna_profiles.delete_many({"project_id": project_id})
    await db.chat_sessions.delete_many({"project_id": project_id})
    await db.messages.delete_many({"project_id": project_id})
    await db.reports.delete_many({"project_id": project_id})
    await db.documentation.delete_many({"project_id": project_id})

    from app.embeddings.embedding_engine import EmbeddingEngine

    ee = EmbeddingEngine()
    await ee.delete_project_embeddings(project_id)

    return api_response(message="Project deleted successfully")


@router.post("/{project_id}/upload")
async def upload_files(project_id: str, files: List[UploadFile] = File(...)):
    db = get_db()
    from bson.objectid import ObjectId

    project = await db.projects.find_one({"_id": ObjectId(project_id)})
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    file_contents = {}
    for file in files:
        content = await file.read()
        try:
            file_contents[file.filename] = content.decode("utf-8", errors="ignore")
        except UnicodeDecodeError:
            continue

    if not file_contents:
        raise HTTPException(status_code=400, detail="No valid files uploaded")

    await db.projects.update_one(
        {"_id": ObjectId(project_id)},
        {"$set": {"file_count": len(file_contents), "status": "parsing"}},
    )

    parser = ParserOrchestrator()
    parse_result = await parser.parse(file_contents)

    from app.parser.base.base_parser import ParsedResource, ParsedRelationship

    resources = parse_result.resources
    relationships = parse_result.relationships

    if resources:
        rs_docs = []
        for r in resources:
            rs_docs.append(
                {
                    "project_id": project_id,
                    "type": r.type,
                    "name": r.name,
                    "provider": r.provider,
                    "file": r.file,
                    "line": r.line,
                    "properties": r.properties,
                    "module": r.module,
                    "region": r.region,
                    "tags": r.tags,
                    "description": r.description,
                }
            )
        await db.resources.delete_many({"project_id": project_id})
        await db.resources.insert_many(rs_docs)

    if relationships:
        rel_docs = []
        for r in relationships:
            rel_docs.append(
                {
                    "project_id": project_id,
                    "source": r.source,
                    "target": r.target,
                    "relationship": r.relationship,
                    "confidence": r.confidence,
                    "evidence": r.evidence,
                }
            )
        await db.relationships.delete_many({"project_id": project_id})
        await db.relationships.insert_many(rel_docs)

    from app.graph.knowledge_graph import KnowledgeGraphEngine

    kg = KnowledgeGraphEngine()
    graph_data = kg.build(resources, relationships)
    await db.knowledge_graph.update_one(
        {"project_id": project_id},
        {"$set": {"graph": graph_data, "summary": graph_data.get("summary", {})}},
        upsert=True,
    )

    from app.embeddings.embedding_engine import EmbeddingEngine

    ee = EmbeddingEngine()
    await ee.index_resources(
        project_id,
        [
            {
                "name": r.name,
                "type": r.type,
                "provider": r.provider,
                "properties": r.properties,
                "tags": r.tags,
            }
            for r in resources
        ],
    )

    from app.security.analyzer import SecurityAnalyzer

    sa = SecurityAnalyzer()
    security = sa.analyze(resources, relationships)
    await db.security_analysis.update_one(
        {"project_id": project_id},
        {"$set": {**security, "project_id": project_id}},
        upsert=True,
    )

    from app.analytics.dna_calculator import DNACalculator

    dc = DNACalculator()
    dna = dc.calculate(resources, relationships, security)
    await db.dna_profiles.update_one(
        {"project_id": project_id},
        {"$set": {**dna, "project_id": project_id}},
        upsert=True,
    )

    await db.projects.update_one(
        {"_id": ObjectId(project_id)},
        {
            "$set": {
                "status": "ready",
                "project_type": parse_result.project_type,
                "resource_count": len(resources),
                "summary": parse_result.summary,
                "updated_at": datetime.utcnow(),
            }
        },
    )

    return api_response(
        data={
            "project_id": project_id,
            "status": "ready",
            "project_type": parse_result.project_type,
            "resource_count": len(resources),
            "relationship_count": len(relationships),
            "warnings": parse_result.warnings,
        }
    )
