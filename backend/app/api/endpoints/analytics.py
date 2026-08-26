from fastapi import APIRouter, HTTPException, Query
from app.database.mongodb import get_db
from app.schemas.api import api_response
from app.reports.report_generator import ReportGenerator

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get("/dna/{project_id}")
async def get_dna(project_id: str):
    db = get_db()
    dna = await db.dna_profiles.find_one({"project_id": project_id})
    if not dna:
        return api_response(
            data={
                "overall": 0,
                "level": "No Data",
                "security": 0,
                "scalability": 0,
                "availability": 0,
            }
        )
    dna.pop("_id", None)
    return api_response(data=dna)


@router.get("/security/{project_id}")
async def get_security(project_id: str):
    db = get_db()
    security = await db.security_analysis.find_one({"project_id": project_id})
    if not security:
        return api_response(
            data={"score": 0, "risks": [], "summary": "No security analysis available"}
        )
    security.pop("_id", None)
    return api_response(data=security)


@router.get("/recommendations/{project_id}")
async def get_recommendations(project_id: str):
    db = get_db()
    security = await db.security_analysis.find_one({"project_id": project_id})
    if not security:
        return api_response(data=[])

    recommendations = []
    risks = security.get("risks", [])
    for risk in risks[:10]:
        recommendations.append(
            {
                "title": risk.get("title", "Issue detected"),
                "description": risk.get("description", ""),
                "priority": risk.get("severity", "medium"),
                "category": risk.get("category", "general"),
                "recommendation": risk.get("recommendation", ""),
                "confidence": risk.get("confidence", 0.85),
                "status": "suggested",
            }
        )

    return api_response(data=recommendations)


@router.get("/overview/{project_id}")
async def get_analytics_overview(project_id: str):
    db = get_db()
    dna = await db.dna_profiles.find_one({"project_id": project_id})
    security = await db.security_analysis.find_one({"project_id": project_id})
    resources = await db.resources.count_documents({"project_id": project_id})
    relationships_count = await db.relationships.count_documents(
        {"project_id": project_id}
    )

    dna_data = {}
    if dna:
        dna_data = {
            "overall": dna.get("overall", 0),
            "security_score": dna.get("security", 0),
            "scalability": dna.get("scalability", 0),
            "availability": dna.get("availability", 0),
            "level": dna.get("level", "Unknown"),
        }

    security_data = {}
    if security:
        security_data = {
            "score": security.get("score", 0),
            "critical_risks": sum(
                1 for r in security.get("risks", []) if r.get("severity") == "critical"
            ),
            "high_risks": sum(
                1 for r in security.get("risks", []) if r.get("severity") == "high"
            ),
        }

    return api_response(
        data={
            "resource_count": resources,
            "relationship_count": relationships_count,
            "dna": dna_data,
            "security": security_data,
        }
    )


@router.get("/report/{project_id}")
async def generate_report(project_id: str, report_type: str = Query("summary")):
    db = get_db()

    if report_type == "dna":
        dna = await db.dna_profiles.find_one({"project_id": project_id})
        if not dna:
            raise HTTPException(status_code=404, detail="DNA profile not found")
        report_content = ReportGenerator.generate_dna_report(dna)

    elif report_type == "security":
        security = await db.security_analysis.find_one({"project_id": project_id})
        if not security:
            raise HTTPException(status_code=404, detail="Security analysis not found")
        report_content = ReportGenerator.generate_security_report(security)

    elif report_type == "summary":
        project = await db.projects.find_one(
            {"_id": __import__("bson").objectid.ObjectId(project_id)}
        )
        resources = await db.resources.find({"project_id": project_id}).to_list(1000)
        dna = await db.dna_profiles.find_one({"project_id": project_id})
        report_content = ReportGenerator.generate_summary_report(
            project, resources, dna
        )

    else:
        raise HTTPException(
            status_code=400, detail=f"Unknown report type: {report_type}"
        )

    return api_response(
        data={
            "content": report_content,
            "type": report_type,
            "project_id": project_id,
        }
    )
