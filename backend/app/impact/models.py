from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Any, Dict, List, Optional


class AnalysisStatus(str, Enum):
    COMPLETE = "complete"
    COMPLETE_WITH_LIMITATIONS = "complete_with_limitations"
    INCOMPLETE = "incomplete"
    FAILED = "failed"


@dataclass
class Diagnostic:
    code: str
    severity: str  # "info", "warning", "error"
    category: str
    message: str
    file: Optional[str] = None
    resource_id: Optional[str] = None
    compromises_completeness: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class SnapshotResource:
    identity: str
    scope: str
    type: str
    name: str
    provider: Optional[str] = None
    file: Optional[str] = None
    line: Optional[int] = None
    properties: Dict[str, Any] = field(default_factory=dict)
    tags: Dict[str, str] = field(default_factory=dict)


@dataclass
class SnapshotRelationship:
    source: str
    target: str
    relationship: str
    confidence: float = 1.0
    evidence: Optional[str] = None


@dataclass
class InfrastructureSnapshot:
    revision_sha: str
    revision_ref: str
    scope_path: Optional[str]
    format: str
    resources: Dict[str, SnapshotResource] = field(default_factory=dict)
    relationships: List[SnapshotRelationship] = field(default_factory=list)
    security_findings: List[Dict[str, Any]] = field(default_factory=list)
    indeterminate_checks: List[Dict[str, Any]] = field(default_factory=list)
    security_score: float = 100.0
    diagnostics: List[Diagnostic] = field(default_factory=list)
    status: AnalysisStatus = AnalysisStatus.COMPLETE
    limitations: List[str] = field(default_factory=list)


@dataclass
class AttributeChange:
    path: str
    change_type: str  # "added", "removed", "modified"
    previous: Any = None
    current: Any = None
    redacted: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ResourceChange:
    identity: str
    type: str
    name: str
    change_type: str  # "added", "removed", "modified", "relocated"
    previous_file: Optional[str] = None
    current_file: Optional[str] = None
    previous_line: Optional[int] = None
    current_line: Optional[int] = None
    attribute_changes: List[AttributeChange] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["attribute_changes"] = [a.to_dict() for a in self.attribute_changes]
        return d


@dataclass
class RelationshipChange:
    source: str
    target: str
    relationship: str
    change_type: str  # "added", "removed"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ImpactedResource:
    identity: str
    type: str
    name: str
    depth: int
    path: List[str]
    graph_source: str  # "base", "head", "both"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class DependencyImpact:
    origin_identity: str
    origin_change_type: str
    direct_consumers: List[ImpactedResource] = field(default_factory=list)
    indirect_consumers: List[ImpactedResource] = field(default_factory=list)
    total_affected: int = 0
    max_depth: int = 0
    note: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "origin_identity": self.origin_identity,
            "origin_change_type": self.origin_change_type,
            "direct_consumers": [c.to_dict() for c in self.direct_consumers],
            "indirect_consumers": [c.to_dict() for c in self.indirect_consumers],
            "total_affected": self.total_affected,
            "max_depth": self.max_depth,
            "note": self.note,
        }


@dataclass
class SecurityRegression:
    finding_id: str
    rule_id: str
    status: str  # "introduced", "resolved", "updated", "unchanged"
    severity: str
    previous_severity: Optional[str]
    resource_identity: str
    title: str
    description: str
    recommendation: str
    file: Optional[str] = None
    line: Optional[int] = None
    property_path: Optional[str] = None
    previous_evidence: Optional[str] = None
    current_evidence: Optional[str] = None
    downstream_consumers: List[str] = field(default_factory=list)
    limitation: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ImpactReport:
    schema_version: str
    analysis: Dict[str, Any]
    summary: Dict[str, int]
    resource_changes: List[ResourceChange] = field(default_factory=list)
    relationship_changes: List[RelationshipChange] = field(default_factory=list)
    dependency_impacts: List[DependencyImpact] = field(default_factory=list)
    security_regressions: List[SecurityRegression] = field(default_factory=list)
    diagnostics: List[Diagnostic] = field(default_factory=list)
    limitations: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "analysis": self.analysis,
            "summary": self.summary,
            "resource_changes": [r.to_dict() for r in self.resource_changes],
            "relationship_changes": [r.to_dict() for r in self.relationship_changes],
            "dependency_impacts": [d.to_dict() for d in self.dependency_impacts],
            "security_regressions": [s.to_dict() for s in self.security_regressions],
            "diagnostics": [diag.to_dict() for diag in self.diagnostics],
            "limitations": list(self.limitations),
        }
