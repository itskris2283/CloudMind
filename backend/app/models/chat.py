from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel


class ChatMessage(BaseModel):
    role: str  # user, assistant, system
    content: str
    metadata: Dict[str, Any] = {}


class ChatSessionCreate(BaseModel):
    project_id: str
    title: Optional[str] = None


class ChatSessionResponse(BaseModel):
    id: str
    project_id: str
    title: str
    message_count: int = 0
    created_at: datetime
    updated_at: datetime


class ChatRequest(BaseModel):
    project_id: str
    message: str
    session_id: Optional[str] = None
    model: Optional[str] = None
    temperature: Optional[float] = 0.7


class ChatResponse(BaseModel):
    session_id: str
    message: str
    sources: List[Dict[str, Any]] = []
    confidence: str = "high"  # high, medium, low
    suggestions: List[str] = []
