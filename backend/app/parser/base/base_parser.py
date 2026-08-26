from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, field


@dataclass
class ParsedResource:
    type: str
    name: str
    provider: Optional[str] = None
    file: Optional[str] = None
    line: Optional[int] = None
    properties: Dict[str, Any] = field(default_factory=dict)
    module: Optional[str] = None
    region: Optional[str] = None
    tags: Dict[str, str] = field(default_factory=dict)
    description: Optional[str] = None


@dataclass
class ParsedRelationship:
    source: str
    target: str
    relationship: str
    confidence: float = 1.0
    evidence: Optional[str] = None


@dataclass
class ParseResult:
    project_type: str
    resources: List[ParsedResource] = field(default_factory=list)
    relationships: List[ParsedRelationship] = field(default_factory=list)
    files: List[Dict[str, Any]] = field(default_factory=list)
    modules: List[Dict[str, Any]] = field(default_factory=list)
    variables: List[Dict[str, Any]] = field(default_factory=list)
    outputs: List[Dict[str, Any]] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    summary: Optional[str] = None


class BaseParser(ABC):
    @abstractmethod
    async def parse(self, files: Dict[str, str]) -> ParseResult:
        pass

    @abstractmethod
    def detect(self, files: Dict[str, str]) -> bool:
        pass
