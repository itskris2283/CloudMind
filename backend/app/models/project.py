from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel
from enum import Enum


class ProjectType(str, Enum):
    TERRAFORM = "terraform"
    DOCKER_COMPOSE = "docker_compose"
    KUBERNETES = "kubernetes"
    HELM = "helm"
    CLOUDFORMATION = "cloudformation"
    MIXED = "mixed"
    UNKNOWN = "unknown"


class ProjectStatus(str, Enum):
    UPLOADING = "uploading"
    PARSING = "parsing"
    ANALYZING = "analyzing"
    READY = "ready"
    ERROR = "error"


class ProjectCreate(BaseModel):
    name: str
    description: Optional[str] = None


class ProjectResponse(BaseModel):
    id: str
    name: str
    description: Optional[str] = None
    project_type: ProjectType
    status: ProjectStatus
    user_id: str
    resource_count: int = 0
    file_count: int = 0
    created_at: datetime
    updated_at: datetime
    summary: Optional[str] = None


class ProjectInDB(BaseModel):
    id: str
    name: str
    description: Optional[str] = None
    project_type: ProjectType = ProjectType.UNKNOWN
    status: ProjectStatus = ProjectStatus.UPLOADING
    user_id: str
    resource_count: int = 0
    file_count: int = 0
    architecture_type: Optional[str] = None
    complexity_score: Optional[float] = None
    summary: Optional[str] = None
    created_at: datetime = datetime.utcnow()
    updated_at: datetime = datetime.utcnow()
