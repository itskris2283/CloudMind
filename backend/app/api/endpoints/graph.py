from fastapi import APIRouter, HTTPException, Query
from typing import Optional
from app.database.mongodb import get_db
from app.schemas.api import api_response
from app.graph.knowledge_graph import KnowledgeGraphEngine

router = APIRouter(prefix="/graph", tags=["Knowledge Graph"])


@router.get("/project/{project_id}")
async def get_project_graph(project_id: str):
    db = get_db()
    kg = await db.knowledge_graph.find_one({"project_id": project_id})
    if not kg:
        return api_response(
            data={"nodes": [], "edges": [], "summary": {"nodes": 0, "edges": 0}}
        )

    return api_response(data=kg.get("graph", {"nodes": [], "edges": []}))


@router.get("/project/{project_id}/summary")
async def get_graph_summary(project_id: str):
    db = get_db()
    kg = await db.knowledge_graph.find_one({"project_id": project_id})
    if not kg:
        return api_response(data={"nodes": 0, "edges": 0})

    return api_response(data=kg.get("summary", {}))


@router.get("/resource/{resource_id}")
async def get_resource_graph_info(resource_id: str):
    db = get_db()
    from bson.objectid import ObjectId

    doc = await db.resources.find_one({"_id": ObjectId(resource_id)})
    if not doc:
        raise HTTPException(status_code=404, detail="Resource not found")

    name = doc["name"]
    project_id = doc["project_id"]

    all_resources = await db.resources.find({"project_id": project_id}).to_list(1000)
    all_relationships = await db.relationships.find({"project_id": project_id}).to_list(
        1000
    )

    from app.parser.base.base_parser import ParsedResource, ParsedRelationship

    resources = [
        ParsedResource(
            type=r["type"],
            name=r["name"],
            provider=r.get("provider"),
            properties=r.get("properties", {}),
            module=r.get("module"),
            tags=r.get("tags", {}),
        )
        for r in all_resources
    ]
    relationships = [
        ParsedRelationship(
            source=r["source"],
            target=r["target"],
            relationship=r["relationship"],
            confidence=r.get("confidence", 1.0),
        )
        for r in all_relationships
    ]

    kg = KnowledgeGraphEngine()
    kg.build(resources, relationships)

    node = kg.get_node(name)
    rels = kg.get_node_relationships(name)

    return api_response(
        data={
            "node": node,
            "relationships": rels,
            "impact": kg.get_impact_analysis(name),
        }
    )


@router.get("/dependencies/{resource_name}")
async def get_dependencies(project_id: str = Query(...), resource_name: str = ""):
    db = get_db()
    deps = await db.relationships.find(
        {"project_id": project_id, "source": resource_name}
    ).to_list(100)

    return api_response(
        data=[
            {
                "target": d["target"],
                "relationship": d["relationship"],
                "confidence": d.get("confidence"),
            }
            for d in deps
        ]
    )


@router.get("/consumers/{resource_name}")
async def get_consumers(project_id: str = Query(...), resource_name: str = ""):
    db = get_db()
    cons = await db.relationships.find(
        {"project_id": project_id, "target": resource_name}
    ).to_list(100)

    return api_response(
        data=[
            {
                "source": c["source"],
                "relationship": c["relationship"],
                "confidence": c.get("confidence"),
            }
            for c in cons
        ]
    )


@router.get("/communities/{project_id}")
async def get_communities(project_id: str):
    db = get_db()
    all_resources = await db.resources.find({"project_id": project_id}).to_list(1000)
    all_relationships = await db.relationships.find({"project_id": project_id}).to_list(
        1000
    )

    from app.parser.base.base_parser import ParsedResource, ParsedRelationship

    resources = [
        ParsedResource(type=r["type"], name=r["name"], provider=r.get("provider"))
        for r in all_resources
    ]
    relationships = [
        ParsedRelationship(
            source=r["source"],
            target=r["target"],
            relationship=r["relationship"],
            confidence=r.get("confidence", 1.0),
        )
        for r in all_relationships
    ]

    kg = KnowledgeGraphEngine()
    kg.build(resources, relationships)

    communities = kg.get_communities()
    return api_response(
        data={
            "count": len(communities),
            "communities": [
                {"id": i, "members": comm[:10], "size": len(comm)}
                for i, comm in enumerate(communities)
            ],
        }
    )


@router.get("/central/{project_id}")
async def get_central_resources(project_id: str, top_n: int = 10):
    db = get_db()
    all_resources = await db.resources.find({"project_id": project_id}).to_list(1000)
    all_relationships = await db.relationships.find({"project_id": project_id}).to_list(
        1000
    )

    from app.parser.base.base_parser import ParsedResource, ParsedRelationship

    resources = [ParsedResource(type=r["type"], name=r["name"]) for r in all_resources]
    relationships = [
        ParsedRelationship(
            source=r["source"], target=r["target"], relationship=r["relationship"]
        )
        for r in all_relationships
    ]

    kg = KnowledgeGraphEngine()
    kg.build(resources, relationships)
    central = kg.get_central_resources(top_n)
    return api_response(data=central)


@router.get("/spof/{project_id}")
async def get_single_points_of_failure(project_id: str):
    db = get_db()
    all_resources = await db.resources.find({"project_id": project_id}).to_list(1000)
    all_relationships = await db.relationships.find({"project_id": project_id}).to_list(
        1000
    )

    from app.parser.base.base_parser import ParsedResource, ParsedRelationship

    resources = [ParsedResource(type=r["type"], name=r["name"]) for r in all_resources]
    relationships = [
        ParsedRelationship(
            source=r["source"], target=r["target"], relationship=r["relationship"]
        )
        for r in all_relationships
    ]

    kg = KnowledgeGraphEngine()
    kg.build(resources, relationships)
    spofs = kg.detect_single_points_of_failure()
    return api_response(data=spofs)
