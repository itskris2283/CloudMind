from datetime import datetime
from typing import Optional, Dict, Any, List
from pydantic import BaseModel


class DNAProfile(BaseModel):
    project_id: str
    security: float = 0
    scalability: float = 0
    availability: float = 0
    reliability: float = 0
    networking: float = 0
    performance: float = 0
    automation: float = 0
    maintainability: float = 0
    documentation: float = 0
    monitoring: float = 0
    cost_efficiency: float = 0
    disaster_recovery: float = 0
    operational_readiness: float = 0
    overall: float = 0
    level: str = "Pending"
    created_at: datetime = datetime.utcnow()


class Risk(BaseModel):
    severity: str  # critical, high, medium, low, informational
    category: str
    title: str
    description: str
    evidence: str
    confidence: float
    affected_resources: List[str] = []
    recommendation: str
    estimated_effort: Optional[str] = None


class Recommendation(BaseModel):
    id: str
    project_id: str
    title: str
    description: str
    reason: str
    priority: str  # critical, high, medium, low
    category: str
    evidence: str
    confidence: float
    estimated_time: Optional[str] = None
    difficulty: str = "medium"
    expected_improvement: Optional[str] = None
    related_resources: List[str] = []
    status: str = "suggested"  # suggested, accepted, in_progress, completed, archived
    created_at: datetime = datetime.utcnow()
    updated_at: datetime = datetime.utcnow()


class SecurityAnalysis(BaseModel):
    project_id: str
    score: float = 0
    risks: List[Risk] = []
    open_ports: int = 0
    public_resources: int = 0
    weak_security_groups: int = 0
    unencrypted_storage: int = 0
    hardcoded_secrets: int = 0
    missing_backups: int = 0
    dangerous_policies: int = 0
    summary: Optional[str] = None
    created_at: datetime = datetime.utcnow()
