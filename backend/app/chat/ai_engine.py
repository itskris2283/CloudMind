import json
from typing import List, Dict, Any, Optional, AsyncGenerator
import httpx
from app.config.settings import settings
from app.database.mongodb import get_db
from app.graph.knowledge_graph import KnowledgeGraphEngine
from app.embeddings.embedding_engine import EmbeddingEngine


class AIEngine:
    def __init__(self):
        self.embedding_engine = EmbeddingEngine()

    async def chat(
        self,
        message: str,
        project_id: str,
        session_id: Optional[str] = None,
        model: Optional[str] = None,
        temperature: float = 0.7,
        stream: bool = False,
    ):
        db = get_db()
        from bson.objectid import ObjectId

        project = await db.projects.find_one({"_id": ObjectId(project_id)})
        if not project:
            return {"error": "Project not found"}

        context = await self._build_context(project_id, message)
        conversation_history = await self._get_conversation_history(session_id)

        system_prompt = self._build_system_prompt(project, context)
        messages = [{"role": "system", "content": system_prompt}]
        messages.extend(conversation_history)
        messages.append({"role": "user", "content": message})

        response = await self._call_openrouter(
            messages, model or settings.OPENROUTER_MODEL, temperature
        )

        await self._save_message(session_id, "user", message)
        await self._save_message(session_id, "assistant", response)

        return {
            "response": response,
            "sources": context.get("sources", []),
            "confidence": self._calculate_confidence(context),
        }

    async def _build_context(self, project_id: str, query: str) -> Dict[str, Any]:
        db = get_db()
        from bson.objectid import ObjectId

        project = await db.projects.find_one({"_id": ObjectId(project_id)})
        resources = await db.resources.find({"project_id": project_id}).to_list(100)
        relationships = await db.relationships.find({"project_id": project_id}).to_list(
            100
        )
        dna = await db.dna_profiles.find_one({"project_id": project_id})
        security = await db.security_analysis.find_one({"project_id": project_id})

        semantic_results = await self.embedding_engine.search(
            query, project_id, top_k=5
        )

        sources = []
        for r in semantic_results:
            if r.get("metadata"):
                sources.append(
                    {
                        "name": r["metadata"].get("resource_name", ""),
                        "type": r["metadata"].get("resource_type", ""),
                        "relevance": round(1 - r.get("distance", 0), 3),
                    }
                )

        resource_types = {}
        for r in resources:
            t = r.get("type", "unknown")
            resource_types[t] = resource_types.get(t, 0) + 1

        return {
            "project_name": project.get("name", "Unnamed"),
            "project_type": project.get("project_type", "unknown"),
            "architecture_type": project.get("architecture_type", "unknown"),
            "resource_count": len(resources),
            "relationship_count": len(relationships),
            "resource_types": resource_types,
            "dna": dna,
            "security": security,
            "sources": sources,
            "semantic_context": [r.get("content", "") for r in semantic_results],
        }

    def _build_system_prompt(self, project: Dict, context: Dict) -> str:
        resource_types_str = "\n".join(
            f"  - {t}: {c}"
            for t, c in sorted(
                context.get("resource_types", {}).items(), key=lambda x: -x[1]
            )[:15]
        )

        security_info = ""
        if context.get("security"):
            sec = context["security"]
            security_info = f"""
Security Score: {sec.get("score", "N/A")}/100
Critical Issues: {sec.get("risks", [])[:5]}"""

        dna_info = ""
        if context.get("dna"):
            d = context["dna"]
            dna_info = f"""
Infrastructure DNA:
  Security: {d.get("security", "N/A")}
  Scalability: {d.get("scalability", "N/A")}
  Availability: {d.get("availability", "N/A")}
  Cost Efficiency: {d.get("cost_efficiency", "N/A")}
  Overall: {d.get("overall", "N/A")}/100 ({d.get("level", "N/A")})"""

        semantic_context = ""
        if context.get("semantic_context"):
            semantic_context = "\nRelevant Context:\n" + "\n---\n".join(
                context["semantic_context"][:3]
            )

        return f"""You are CloudMind, an expert AI Cloud Architect. You analyze infrastructure and provide expert insights.

You are analyzing a {context["project_type"]} project named "{context["project_name"]}".

Architecture: {context.get("architecture_type", "Unknown")}
Total Resources: {context["resource_count"]}
Total Relationships: {context["relationship_count"]}

Resource Types:
{resource_types_str}
{dna_info}
{security_info}
{semantic_context}

Rules:
1. Always ground your answers in the uploaded infrastructure.
2. Do not invent resources, services, or configurations that do not exist.
3. If information is missing, state that it could not be determined from the infrastructure.
4. Provide specific, actionable recommendations when possible.
5. Use evidence from the infrastructure to support your reasoning.
6. When discussing security, reference specific resources and configurations.
7. Format responses with clear sections when appropriate."""

    async def _get_conversation_history(self, session_id: Optional[str]) -> List[Dict]:
        if not session_id:
            return []

        db = get_db()
        messages = (
            await db.messages.find({"session_id": session_id})
            .sort("created_at", -1)
            .limit(10)
            .to_list(10)
        )

        messages.reverse()
        return [{"role": m["role"], "content": m["content"]} for m in messages]

    async def _call_openrouter(
        self, messages: List[Dict], model: str, temperature: float
    ) -> str:
        api_key = settings.OPENROUTER_API_KEY
        if not api_key:
            return "AI engine is not configured. Please set OPENROUTER_API_KEY in your environment."

        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                f"{settings.OPENROUTER_BASE_URL}/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": model,
                    "messages": messages,
                    "temperature": temperature,
                    "max_tokens": 4096,
                },
            )

            if response.status_code != 200:
                return f"AI service returned an error: {response.status_code}"

            data = response.json()
            return data["choices"][0]["message"]["content"]

    async def _save_message(self, session_id: Optional[str], role: str, content: str):
        if not session_id:
            return
        db = get_db()
        await db.messages.insert_one(
            {
                "session_id": session_id,
                "role": role,
                "content": content,
            }
        )

    def _calculate_confidence(self, context: Dict) -> str:
        sources = context.get("sources", [])
        if sources and any(s.get("relevance", 0) > 0.7 for s in sources):
            return "high"
        elif sources:
            return "medium"
        return "low"

    async def generate_documentation(
        self, project_id: str, doc_type: str = "full"
    ) -> str:
        db = get_db()
        from bson.objectid import ObjectId

        project = await db.projects.find_one({"_id": ObjectId(project_id)})
        resources = await db.resources.find({"project_id": project_id}).to_list(500)
        relationships = await db.relationships.find({"project_id": project_id}).to_list(
            500
        )
        dna = await db.dna_profiles.find_one({"project_id": project_id})

        context = await self._build_context(project_id, "generate documentation")

        sections = []
        if doc_type in ("full", "overview"):
            sections.append(self._generate_overview(project, context))
        if doc_type in ("full", "architecture"):
            sections.append(
                self._generate_architecture_section(resources, relationships)
            )
        if doc_type in ("full", "resources"):
            sections.append(self._generate_resources_section(resources))
        if doc_type in ("full", "security"):
            sections.append(self._generate_security_section(dna))
        if doc_type in ("full", "dependencies"):
            sections.append(self._generate_dependencies_section(relationships))

        return (
            "\n\n".join(sections)
            if sections
            else "Documentation generation requires parsed infrastructure."
        )

    def _generate_overview(self, project: Optional[Dict], context: Dict) -> str:
        name = project.get("name", "Unnamed") if project else "Unnamed"
        return f"""# Infrastructure Overview

## Project: {name}
**Type:** {context.get("project_type", "Unknown")}
**Architecture:** {context.get("architecture_type", "Unknown")}
**Total Resources:** {context.get("resource_count", 0)}

This document provides a comprehensive overview of the infrastructure architecture,
resource inventory, security posture, and dependency relationships.
"""

    def _generate_architecture_section(
        self, resources: List, relationships: List
    ) -> str:
        text = "## Architecture\n\n"
        resource_types = {}
        for r in resources:
            t = r.get("type", "unknown")
            resource_types[t] = resource_types.get(t, 0) + 1

        text += "### Resource Inventory\n\n"
        for rtype, count in sorted(resource_types.items(), key=lambda x: -x[1]):
            text += f"- **{rtype}**: {count}\n"

        return text

    def _generate_resources_section(self, resources: List) -> str:
        text = "## Resources\n\n"
        for r in resources[:20]:
            name = r.get("name", "unknown")
            rtype = r.get("type", "unknown")
            desc = r.get("description") or r.get("purpose") or ""
            text += f"### {name}\n"
            text += f"- **Type:** {rtype}\n"
            if desc:
                text += f"- **Description:** {desc}\n"
            text += "\n"
        return text

    def _generate_security_section(self, dna: Optional[Dict]) -> str:
        text = "## Security\n\n"
        if dna:
            text += f"- **Security Score:** {dna.get('security', 'N/A')}/100\n"
            text += f"- **Overall Score:** {dna.get('overall', 'N/A')}/100\n"
            text += f"- **Level:** {dna.get('level', 'N/A')}\n"
        else:
            text += "Security analysis not available.\n"
        return text

    def _generate_dependencies_section(self, relationships: List) -> str:
        text = "## Dependencies\n\n"
        rel_types = {}
        for r in relationships:
            rel = r.get("relationship", "unknown")
            rel_types[rel] = rel_types.get(rel, 0) + 1

        for rel, count in sorted(rel_types.items(), key=lambda x: -x[1]):
            text += f"- **{rel}**: {count}\n"

        return text

    async def generate_report(self, project_id: str, report_type: str) -> str:
        if report_type == "security":
            return await self._generate_security_report(project_id)
        elif report_type == "architecture":
            return await self._generate_architecture_report(project_id)
        elif report_type == "summary":
            return await self._generate_summary_report(project_id)
        else:
            return await self.generate_documentation(project_id)

    async def _generate_security_report(self, project_id: str) -> str:
        db = get_db()
        from bson.objectid import ObjectId

        security = await db.security_analysis.find_one({"project_id": project_id})
        if not security:
            return "No security analysis found. Run security analysis first."

        risks = security.get("risks", [])
        text = "# Security Report\n\n"
        text += f"**Security Score:** {security.get('score', 'N/A')}/100\n\n"
        text += "## Risks Found\n\n"

        for risk in risks:
            text += f"### [{risk.get('severity', 'UNKNOWN').upper()}] {risk.get('title', 'Untitled')}\n"
            text += f"- **Description:** {risk.get('description', '')}\n"
            text += f"- **Recommendation:** {risk.get('recommendation', '')}\n"
            text += f"- **Confidence:** {risk.get('confidence', 0) * 100}%\n\n"

        return text

    async def _generate_architecture_report(self, project_id: str) -> str:
        db = get_db()
        from bson.objectid import ObjectId

        project = await db.projects.find_one({"_id": ObjectId(project_id)})
        resources = await db.resources.find({"project_id": project_id}).to_list(500)
        dna = await db.dna_profiles.find_one({"project_id": project_id})

        text = "# Architecture Review Report\n\n"
        text += f"**Project:** {project.get('name', 'Unnamed')}\n" if project else ""
        text += (
            f"**Architecture:** {project.get('architecture_type', 'Unknown')}\n"
            if project
            else ""
        )
        text += f"**Resources:** {len(resources)}\n\n"

        if dna:
            text += "## Infrastructure DNA\n\n"
            for key in [
                "security",
                "scalability",
                "availability",
                "cost_efficiency",
                "performance",
                "documentation",
                "overall",
            ]:
                val = dna.get(key, "N/A")
                text += f"- **{key.replace('_', ' ').title()}:** {val}/100\n"

        return text

    async def _generate_summary_report(self, project_id: str) -> str:
        db = get_db()
        from bson.objectid import ObjectId

        project = await db.projects.find_one({"_id": ObjectId(project_id)})
        resources = await db.resources.find({"project_id": project_id}).to_list(500)
        dna = await db.dna_profiles.find_one({"project_id": project_id})

        resource_types = {}
        for r in resources:
            t = r.get("type", "unknown")
            resource_types[t] = resource_types.get(t, 0) + 1

        text = "# Infrastructure Summary\n\n"
        text += f"**Project:** {project.get('name', 'Unnamed')}\n" if project else ""
        text += (
            f"**Type:** {project.get('project_type', 'Unknown')}\n" if project else ""
        )
        text += f"**Total Resources:** {len(resources)}\n"
        text += f"**Total Types:** {len(resource_types)}\n\n"

        text += "## Resources by Type\n\n"
        for rtype, count in sorted(resource_types.items(), key=lambda x: -x[1]):
            text += f"- **{rtype}**: {count}\n"

        if dna:
            text += f"\n## Overall Health\n"
            text += f"- **DNA Score:** {dna.get('overall', 'N/A')}/100 ({dna.get('level', 'N/A')})\n"

        return text
