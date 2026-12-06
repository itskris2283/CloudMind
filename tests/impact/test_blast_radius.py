import pytest
from app.graph.knowledge_graph import KnowledgeGraphEngine
from app.impact.analyzer import ImpactAnalyzer
from app.parser.base.base_parser import ParsedRelationship, ParsedResource


def test_blast_radius_regression_directionality_and_cycles():
    resources = [
        ParsedResource(type="aws_vpc", name="aws_vpc.main"),
        ParsedResource(type="aws_subnet", name="aws_subnet.pub"),
        ParsedResource(type="aws_instance", name="aws_instance.web"),
        ParsedResource(type="aws_db_instance", name="aws_db_instance.db"),
        ParsedResource(type="aws_s3_bucket", name="aws_s3_bucket.isolated"),
        # Kubernetes routes_to edge should NOT be traversed as Terraform dependency
        ParsedResource(type="kubernetes_ingress", name="ing"),
        ParsedResource(type="kubernetes_service", name="svc"),
    ]
    relationships = [
        ParsedRelationship(source="aws_subnet.pub", target="aws_vpc.main", relationship="references"),
        ParsedRelationship(source="aws_instance.web", target="aws_subnet.pub", relationship="references"),
        ParsedRelationship(source="aws_db_instance.db", target="aws_subnet.pub", relationship="references"),
        # Cycle between instance and db
        ParsedRelationship(source="aws_db_instance.db", target="aws_instance.web", relationship="references"),
        ParsedRelationship(source="aws_instance.web", target="aws_db_instance.db", relationship="references"),
        # Self-loop
        ParsedRelationship(source="aws_vpc.main", target="aws_vpc.main", relationship="references"),
        # K8s routing edge
        ParsedRelationship(source="ing", target="svc", relationship="routes_to"),
    ]

    kg = KnowledgeGraphEngine()
    kg.build(resources, relationships)

    impact = kg.get_impact_analysis("aws_vpc.main")
    affected_names = [a["name"] for a in impact["affected_resources"]]
    assert impact["affected_count"] == 3
    assert set(affected_names) == {"aws_subnet.pub", "aws_instance.web", "aws_db_instance.db"}
    assert "aws_vpc.main" not in affected_names

    depths = {a["name"]: a["depth"] for a in impact["affected_resources"]}
    assert depths["aws_subnet.pub"] == 1
    assert depths["aws_instance.web"] == 2
    assert depths["aws_db_instance.db"] == 2

    # K8s routes_to is excluded from dependency impact
    svc_impact = kg.get_impact_analysis("svc")
    assert svc_impact["affected_count"] == 0


@pytest.mark.asyncio
async def test_deleted_shared_dependency_uses_base_graph():
    base_tf = (
        'resource "aws_vpc" "shared" {\n  cidr_block = "10.0.0.0/16"\n}\n'
        'resource "aws_subnet" "a" {\n  vpc_id = aws_vpc.shared.id\n}\n'
        'resource "aws_subnet" "b" {\n  vpc_id = aws_vpc.shared.id\n}\n'
    )
    head_tf = (
        'resource "aws_subnet" "a" {\n  vpc_id = aws_vpc.shared.id\n}\n'
        'resource "aws_subnet" "b" {\n  vpc_id = aws_vpc.shared.id\n}\n'
    )
    report = await ImpactAnalyzer().analyze_file_maps({"main.tf": base_tf}, {"main.tf": head_tf})
    assert report.summary["removed_resources"] == 1
    imp = next(i for i in report.dependency_impacts if i.origin_identity == "root::aws_vpc.shared")
    assert imp.origin_change_type == "removed"
    assert imp.total_affected == 2
    assert {c.identity for c in imp.direct_consumers} == {"root::aws_subnet.a", "root::aws_subnet.b"}
    assert all(c.graph_source == "base" for c in imp.direct_consumers)
