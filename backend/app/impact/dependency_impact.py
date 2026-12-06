from typing import Dict, List, Set, Tuple
from app.graph.knowledge_graph import KnowledgeGraphEngine
from app.impact.models import (
    DependencyImpact,
    ImpactedResource,
    InfrastructureSnapshot,
    ResourceChange,
)
from app.parser.base.base_parser import ParsedRelationship, ParsedResource


def build_snapshot_graph(snapshot: InfrastructureSnapshot) -> KnowledgeGraphEngine:
    parsed_resources = [
        ParsedResource(
            type=r.type,
            name=r.identity,
            provider=r.provider,
            file=r.file,
            line=r.line,
            properties=r.properties,
            module=r.scope,
            tags=r.tags,
        )
        for r in snapshot.resources.values()
    ]
    parsed_rels = [
        ParsedRelationship(
            source=rel.source,
            target=rel.target,
            relationship=rel.relationship,
            confidence=rel.confidence,
            evidence=rel.evidence,
        )
        for rel in snapshot.relationships
    ]
    kg = KnowledgeGraphEngine()
    kg.build(parsed_resources, parsed_rels)
    return kg


class DependencyImpactAnalyzer:
    """Calculates downstream consumer blast radius across base and head graphs."""

    def analyze(
        self,
        base: InfrastructureSnapshot,
        head: InfrastructureSnapshot,
        resource_changes: List[ResourceChange],
    ) -> Tuple[List[DependencyImpact], Set[str]]:
        base_kg = build_snapshot_graph(base)
        head_kg = build_snapshot_graph(head)

        impacts: List[DependencyImpact] = []
        all_potentially_affected: Set[str] = set()

        for change in resource_changes:
            if change.change_type == "relocated":
                continue

            origin = change.identity
            merged: Dict[str, ImpactedResource] = {}

            if change.change_type == "removed":
                base_res = base_kg.get_impact_analysis(origin)
                for entry in base_res.get("affected_resources", []):
                    cid = entry["name"]
                    merged[cid] = ImpactedResource(
                        identity=cid,
                        type=entry["type"],
                        name=base.resources[cid].name if cid in base.resources else cid,
                        depth=entry["depth"],
                        path=entry["path"],
                        graph_source="base",
                    )
                note = "Resource removed in head; downstream consumers identified from base dependency graph."
            elif change.change_type == "added":
                head_res = head_kg.get_impact_analysis(origin)
                for entry in head_res.get("affected_resources", []):
                    cid = entry["name"]
                    merged[cid] = ImpactedResource(
                        identity=cid,
                        type=entry["type"],
                        name=head.resources[cid].name if cid in head.resources else cid,
                        depth=entry["depth"],
                        path=entry["path"],
                        graph_source="head",
                    )
                note = "New resource added in head; downstream consumers identified from head dependency graph."
            else:
                # modified: combine base and head consumer graphs
                base_map = {
                    e["name"]: e for e in base_kg.get_impact_analysis(origin).get("affected_resources", [])
                }
                head_map = {
                    e["name"]: e for e in head_kg.get_impact_analysis(origin).get("affected_resources", [])
                }
                for cid in sorted(set(base_map.keys()) | set(head_map.keys())):
                    in_b = cid in base_map
                    in_h = cid in head_map
                    entry = head_map[cid] if in_h else base_map[cid]
                    src = "both" if (in_b and in_h) else ("head" if in_h else "base")
                    res_obj = head.resources.get(cid) or base.resources.get(cid)
                    merged[cid] = ImpactedResource(
                        identity=cid,
                        type=entry["type"],
                        name=res_obj.name if res_obj else cid,
                        depth=entry["depth"],
                        path=entry["path"],
                        graph_source=src,
                    )
                note = None

            ordered = sorted(merged.values(), key=lambda x: (x.depth, x.identity))
            direct = [c for c in ordered if c.depth == 1]
            indirect = [c for c in ordered if c.depth > 1]
            max_depth = max((c.depth for c in ordered), default=0)

            for c in ordered:
                all_potentially_affected.add(c.identity)

            impacts.append(
                DependencyImpact(
                    origin_identity=origin,
                    origin_change_type=change.change_type,
                    direct_consumers=direct,
                    indirect_consumers=indirect,
                    total_affected=len(ordered),
                    max_depth=max_depth,
                    note=note,
                )
            )

        return impacts, all_potentially_affected
