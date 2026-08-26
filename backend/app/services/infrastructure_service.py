from typing import Dict, Any, List
from app.database.mongodb import get_db
from app.parser.base.base_parser import ParsedResource, ParsedRelationship, ParseResult
from app.parser.base.parser_orchestrator import ParserOrchestrator
from app.graph.knowledge_graph import KnowledgeGraphEngine
from app.embeddings.embedding_engine import EmbeddingEngine
from app.security.analyzer import SecurityAnalyzer
from app.analytics.dna_calculator import DNACalculator


class InfrastructureService:
    def __init__(self):
        self.parser = ParserOrchestrator()
        self.graph_engine = KnowledgeGraphEngine()
        self.embedding_engine = EmbeddingEngine()
        self.security_analyzer = SecurityAnalyzer()
        self.dna_calculator = DNACalculator()

    async def process_upload(
        self, project_id: str, files: Dict[str, str]
    ) -> Dict[str, Any]:
        db = get_db()

        await db.projects.update_one(
            {"_id": project_id},
            {
                "$set": {
                    "status": "parsing",
                    "updated_at": __import__("datetime").datetime.utcnow(),
                }
            },
        )

        project = await db.projects.find_one({"_id": project_id})
        parse_result = await self.parser.parse(files)

        if parse_result.errors:
            await db.projects.update_one(
                {"_id": project_id},
                {
                    "$set": {
                        "status": "error",
                        "updated_at": __import__("datetime").datetime.utcnow(),
                    }
                },
            )
            return {"status": "error", "errors": parse_result.errors}

        await self._store_resources(project_id, parse_result.resources)
        await self._store_relationships(project_id, parse_result.relationships)
        await self._store_files(project_id, parse_result.files)
        await self._store_variables(project_id, parse_result.variables)
        await self._store_outputs(project_id, parse_result.outputs)
        await self._store_modules(project_id, parse_result.modules)

        graph_data = self.graph_engine.build(
            parse_result.resources, parse_result.relationships
        )
        await self._store_graph(project_id, graph_data)

        await self.embedding_engine.index_resources(
            project_id,
            [
                {
                    "name": r.name,
                    "type": r.type,
                    "provider": r.provider,
                    "properties": r.properties,
                    "tags": r.tags,
                }
                for r in parse_result.resources
            ],
        )

        security = self.security_analyzer.analyze(
            parse_result.resources, parse_result.relationships
        )
        await self._store_security(project_id, security)

        dna = self.dna_calculator.calculate(
            parse_result.resources, parse_result.relationships, security
        )
        await self._store_dna(project_id, dna)

        resource_count = len(parse_result.resources)
        relationship_count = len(parse_result.relationships)

        await db.projects.update_one(
            {"_id": project_id},
            {
                "$set": {
                    "status": "ready",
                    "project_type": parse_result.project_type,
                    "resource_count": resource_count,
                    "resource_count_real": resource_count,
                    "relationship_count": relationship_count,
                    "summary": parse_result.summary,
                    "updated_at": __import__("datetime").datetime.utcnow(),
                }
            },
        )

        return {
            "status": "ready",
            "project_type": parse_result.project_type,
            "resource_count": resource_count,
            "relationship_count": relationship_count,
            "errors": parse_result.errors,
            "warnings": parse_result.warnings,
        }

    async def _store_resources(self, project_id: str, resources: List[ParsedResource]):
        db = get_db()
        if resources:
            await db.resources.delete_many({"project_id": project_id})
            docs = []
            for r in resources:
                docs.append(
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
            await db.resources.insert_many(docs)

    async def _store_relationships(
        self, project_id: str, relationships: List[ParsedRelationship]
    ):
        db = get_db()
        if relationships:
            await db.relationships.delete_many({"project_id": project_id})
            docs = []
            for r in relationships:
                docs.append(
                    {
                        "project_id": project_id,
                        "source": r.source,
                        "target": r.target,
                        "relationship": r.relationship,
                        "confidence": r.confidence,
                        "evidence": r.evidence,
                    }
                )
            await db.relationships.insert_many(docs)

    async def _store_files(self, project_id: str, files: List):
        db = get_db()
        if files:
            await db.uploads.update_one(
                {"project_id": project_id},
                {"$set": {"files": files, "project_id": project_id}},
                upsert=True,
            )

    async def _store_variables(self, project_id: str, variables: List):
        db = get_db()
        if variables:
            await db.resources.update_many(
                {"project_id": project_id, "type": "__variables__"},
                {"$set": {"project_id": project_id, "type": "__variables__"}},
                upsert=False,
            )

    async def _store_outputs(self, project_id: str, outputs: List):
        db = get_db()

    async def _store_modules(self, project_id: str, modules: List):
        db = get_db()

    async def _store_graph(self, project_id: str, graph_data: dict):
        db = get_db()
        await db.knowledge_graph.update_one(
            {"project_id": project_id},
            {
                "$set": {
                    "project_id": project_id,
                    "graph": graph_data,
                    "summary": graph_data.get("summary", {}),
                }
            },
            upsert=True,
        )

    async def _store_security(self, project_id: str, security: dict):
        db = get_db()
        await db.security_analysis.update_one(
            {"project_id": project_id},
            {"$set": {**security, "project_id": project_id}},
            upsert=True,
        )

    async def _store_dna(self, project_id: str, dna: dict):
        db = get_db()
        await db.dna_profiles.update_one(
            {"project_id": project_id},
            {"$set": {**dna, "project_id": project_id}},
            upsert=True,
        )
