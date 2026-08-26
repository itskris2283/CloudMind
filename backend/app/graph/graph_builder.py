from typing import List, Dict, Any
from app.parser.base.base_parser import ParsedResource, ParsedRelationship
from app.graph.knowledge_graph import KnowledgeGraphEngine


class GraphBuilder:
    @staticmethod
    def build_from_db(
        resources: List[Dict[str, Any]],
        relationships: List[Dict[str, Any]],
    ) -> KnowledgeGraphEngine:
        parsed_resources = [
            ParsedResource(
                type=r.get("type", "unknown"),
                name=r.get("name", "unknown"),
                provider=r.get("provider"),
                module=r.get("module"),
                region=r.get("region"),
                tags=r.get("tags", {}),
                properties=r.get("properties", {}),
                description=r.get("description"),
            )
            for r in resources
        ]

        parsed_relationships = [
            ParsedRelationship(
                source=r.get("source", ""),
                target=r.get("target", ""),
                relationship=r.get("relationship", "unknown"),
                confidence=r.get("confidence", 1.0),
                evidence=r.get("evidence"),
            )
            for r in relationships
        ]

        kg = KnowledgeGraphEngine()
        kg.build(parsed_resources, parsed_relationships)
        return kg
