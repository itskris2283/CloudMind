from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel
from enum import Enum


class ReportType(str, Enum):
    ARCHITECTURE_REVIEW = "architecture_review"
    SECURITY_REPORT = "security_report"
    COST_ANALYSIS = "cost_analysis"
    INFRASTRUCTURE_SUMMARY = "infrastructure_summary"
    EXECUTIVE_SUMMARY = "executive_summary"
    OPTIMIZATION_REPORT = "optimization_report"
    DNA_REPORT = "dna_report"
    CUSTOM = "custom"


class ReportCreate(BaseModel):
    project_id: str
    type: ReportType
    title: str
    sections: List[str] = []


class ReportResponse(BaseModel):
    id: str
    project_id: str
    type: ReportType
    title: str
    content: str
    sections: List[str] = []
    version: int = 1
    created_at: datetime
    updated_at: datetime
