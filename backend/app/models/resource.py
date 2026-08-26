from datetime import datetime
from typing import Optional, Dict, Any, List
from pydantic import BaseModel


class ResourceCreate(BaseModel):
    type: str
    name: str
    provider: Optional[str] = None
    file: Optional[str] = None
    line: Optional[int] = None
    properties: Dict[str, Any] = {}
    module: Optional[str] = None
    region: Optional[str] = None
    tags: Dict[str, str] = {}
    description: Optional[str] = None


class ResourceResponse(BaseModel):
    id: str
    project_id: str
    type: str
    name: str
    provider: Optional[str] = None
    file: Optional[str] = None
    line: Optional[int] = None
    properties: Dict[str, Any] = {}
    module: Optional[str] = None
    region: Optional[str] = None
    tags: Dict[str, str] = {}
    purpose: Optional[str] = None
    role: Optional[str] = None
    criticality: Optional[str] = None
    description: Optional[str] = None
    created_at: datetime


class ResourceInDB(BaseModel):
    id: str
    project_id: str
    type: str
    name: str
    provider: Optional[str] = None
    file: Optional[str] = None
    line: Optional[int] = None
    properties: Dict[str, Any] = {}
    module: Optional[str] = None
    region: Optional[str] = None
    tags: Dict[str, str] = {}
    purpose: Optional[str] = None
    role: Optional[str] = None
    criticality: Optional[str] = None
    description: Optional[str] = None
    risk_score: Optional[float] = None
    importance: Optional[float] = None
    embedding_id: Optional[str] = None
    created_at: datetime = datetime.utcnow()
    updated_at: datetime = datetime.utcnow()


class RelationshipCreate(BaseModel):
    source: str
    target: str
    relationship: str
    confidence: float = 1.0
    evidence: Optional[str] = None


class RelationshipResponse(BaseModel):
    id: str
    project_id: str
    source: str
    target: str
    relationship: str
    confidence: float
    evidence: Optional[str] = None
    created_at: datetime
