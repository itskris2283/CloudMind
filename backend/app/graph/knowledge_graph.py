from typing import List, Dict, Any, Optional, Tuple
import networkx as nx
from app.parser.base.base_parser import ParsedResource, ParsedRelationship


class KnowledgeGraphEngine:
    def __init__(self):
        self.graph = nx.MultiDiGraph()

    def build(
        self, resources: List[ParsedResource], relationships: List[ParsedRelationship]
    ) -> Dict[str, Any]:
        self.graph = nx.MultiDiGraph()

        for resource in resources:
            self.graph.add_node(
                resource.name,
                type=resource.type,
                provider=resource.provider,
                module=resource.module,
                region=resource.region,
                tags=resource.tags,
                properties=resource.properties,
                file=resource.file,
                line=resource.line,
                description=resource.description,
            )

        for rel in relationships:
            if self.graph.has_node(rel.source) and self.graph.has_node(rel.target):
                self.graph.add_edge(
                    rel.source,
                    rel.target,
                    relationship=rel.relationship,
                    confidence=rel.confidence,
                    evidence=rel.evidence,
                )

        return self.to_dict()

    def _get_graph_summary(self) -> Dict[str, Any]:
        return {
            "nodes": self.graph.number_of_nodes(),
            "edges": self.graph.number_of_edges(),
            "density": nx.density(self.graph),
            "resource_types": self._count_resource_types(),
            "relationship_types": self._count_relationship_types(),
        }

    def _count_resource_types(self) -> Dict[str, int]:
        counts = {}
        for _, data in self.graph.nodes(data=True):
            rtype = data.get("type", "unknown")
            counts[rtype] = counts.get(rtype, 0) + 1
        return counts

    def _count_relationship_types(self) -> Dict[str, int]:
        counts = {}
        for _, _, data in self.graph.edges(data=True):
            rel = data.get("relationship", "unknown")
            counts[rel] = counts.get(rel, 0) + 1
        return counts

    def get_node(self, name: str) -> Optional[Dict[str, Any]]:
        if self.graph.has_node(name):
            data = dict(self.graph.nodes[name])
            data["id"] = name
            return data
        return None

    def get_node_relationships(self, name: str) -> Dict[str, List[Dict]]:
        dependencies = []
        consumers = []

        if self.graph.has_node(name):
            for _, target, data in self.graph.out_edges(name, data=True):
                dependencies.append(
                    {
                        "target": target,
                        "relationship": data.get("relationship", "unknown"),
                        "confidence": data.get("confidence", 1.0),
                    }
                )

            for source, _, data in self.graph.in_edges(name, data=True):
                consumers.append(
                    {
                        "source": source,
                        "relationship": data.get("relationship", "unknown"),
                        "confidence": data.get("confidence", 1.0),
                    }
                )

        return {"dependencies": dependencies, "consumers": consumers}

    def find_path(self, source: str, target: str) -> List[List[str]]:
        try:
            paths = list(nx.all_simple_paths(self.graph, source, target, cutoff=5))
            return paths
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            return []

    def get_communities(self) -> List[List[str]]:
        undirected = self.graph.to_undirected()
        communities = list(nx.community.greedy_modularity_communities(undirected))
        return [list(c) for c in communities]

    def get_central_resources(self, top_n: int = 10) -> List[Dict[str, Any]]:
        centrality = nx.degree_centrality(self.graph)
        betweenness = nx.betweenness_centrality(self.graph)

        resources = []
        for node, deg_cent in sorted(centrality.items(), key=lambda x: -x[1])[:top_n]:
            resources.append(
                {
                    "name": node,
                    "type": self.graph.nodes[node].get("type", "unknown"),
                    "degree_centrality": round(deg_cent, 3),
                    "betweenness_centrality": round(betweenness.get(node, 0), 3),
                }
            )
        return resources

    def detect_single_points_of_failure(self) -> List[Dict[str, Any]]:
        spofs = []
        for node in self.graph.nodes():
            in_degree = self.graph.in_degree(node)
            out_degree = self.graph.out_degree(node)
            if in_degree >= 3 and out_degree == 0:
                spofs.append(
                    {
                        "name": node,
                        "type": self.graph.nodes[node].get("type", "unknown"),
                        "consumers": in_degree,
                        "reason": f"Resource consumed by {in_degree} other resources with no alternative",
                    }
                )
        return spofs

    def detect_dead_resources(self) -> List[Dict[str, Any]]:
        dead = []
        for node in self.graph.nodes():
            in_degree = self.graph.in_degree(node)
            out_degree = self.graph.out_degree(node)
            if in_degree == 0 and out_degree == 0:
                dead.append(
                    {
                        "name": node,
                        "type": self.graph.nodes[node].get("type", "unknown"),
                        "reason": "Resource has no connections to other resources",
                    }
                )
        return dead

    DEPENDENCY_EDGE_TYPES = {"references", "depends_on"}

    def get_impact_analysis(
        self,
        resource_name: str,
        dependency_edge_types: Optional[set] = None,
    ) -> Dict[str, Any]:
        """Compute downstream consumers potentially impacted by changes to resource_name.

        For consumer-to-dependency edges (e.g. Terraform ``references`` and
        ``depends_on``), downstream consumers are reached by traversing incoming
        edges via cycle-safe BFS. Non-dependency edges such as ``routes_to`` are
        excluded by default.
        """
        if not self.graph.has_node(resource_name):
            return {"affected_count": 0, "affected_resources": [], "message": "Resource not found"}

        allowed_types = (
            dependency_edge_types
            if dependency_edge_types is not None
            else self.DEPENDENCY_EDGE_TYPES
        )

        from collections import deque

        visited = {resource_name}
        queue = deque([(resource_name, 0, [resource_name])])
        affected_entries: List[Dict[str, Any]] = []

        while queue:
            current, depth, path = queue.popleft()
            # Deterministic neighbor ordering
            neighbors = sorted(
                {
                    source
                    for source, _, data in self.graph.in_edges(current, data=True)
                    if data.get("relationship", "unknown") in allowed_types
                }
            )
            for consumer in neighbors:
                if consumer in visited:
                    continue
                visited.add(consumer)
                new_depth = depth + 1
                new_path = path + [consumer]
                affected_entries.append(
                    {
                        "name": consumer,
                        "type": self.graph.nodes[consumer].get("type", "unknown"),
                        "depth": new_depth,
                        "path": new_path,
                    }
                )
                queue.append((consumer, new_depth, new_path))

        affected_entries.sort(key=lambda item: (item["depth"], item["name"]))

        return {
            "affected_count": len(affected_entries),
            "affected_resources": affected_entries,
        }

    def to_dict(self) -> Dict[str, Any]:
        nodes = []
        for node, data in self.graph.nodes(data=True):
            nodes.append(
                {"id": node, **{k: v for k, v in data.items() if k != "properties"}}
            )

        edges = []
        for source, target, data in self.graph.edges(data=True):
            edges.append(
                {
                    "source": source,
                    "target": target,
                    "relationship": data.get("relationship", "unknown"),
                    "confidence": data.get("confidence", 1.0),
                }
            )

        return {"nodes": nodes, "edges": edges, "summary": self._get_graph_summary()}
