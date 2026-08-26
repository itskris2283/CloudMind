import os
from typing import Dict, List, Optional
from app.parser.base.base_parser import BaseParser, ParseResult
from app.parser.terraform.terraform_parser import TerraformParser
from app.parser.docker.docker_compose_parser import DockerComposeParser
from app.parser.docker.dockerfile_parser import DockerfileParser
from app.parser.kubernetes.kubernetes_parser import KubernetesParser
from app.parser.helm.helm_parser import HelmParser
from app.parser.cloudformation.cloudformation_parser import CloudFormationParser


class ParserOrchestrator:
    def __init__(self):
        self.parsers: List[BaseParser] = [
            TerraformParser(),
            DockerComposeParser(),
            DockerfileParser(),
            KubernetesParser(),
            HelmParser(),
            CloudFormationParser(),
        ]

    def detect_project_type(self, files: Dict[str, str]) -> str:
        for parser in self.parsers:
            if parser.detect(files):
                return parser.__class__.__name__.replace("Parser", "").lower()
        return "unknown"

    def get_parser_for_project(
        self, project_type: Optional[str] = None
    ) -> List[BaseParser]:
        if project_type:
            for parser in self.parsers:
                if project_type in parser.__class__.__name__.lower():
                    return [parser]
        return self.parsers

    async def parse(
        self, files: Dict[str, str], project_type: Optional[str] = None
    ) -> ParseResult:
        parsers = self.get_parser_for_project(project_type)

        all_resources = []
        all_relationships = []
        all_errors = []
        all_warnings = []
        all_files = []
        all_modules = []
        all_variables = []
        all_outputs = []
        detected_type = "unknown"

        for parser in parsers:
            if parser.detect(files):
                try:
                    result = await parser.parse(files)
                    all_resources.extend(result.resources)
                    all_relationships.extend(result.relationships)
                    all_files.extend(result.files)
                    all_modules.extend(result.modules)
                    all_variables.extend(result.variables)
                    all_outputs.extend(result.outputs)
                    all_errors.extend(result.errors)
                    all_warnings.extend(result.warnings)
                    detected_type = result.project_type
                except Exception as e:
                    all_errors.append(f"{parser.__class__.__name__}: {str(e)}")

        return ParseResult(
            project_type=detected_type,
            resources=all_resources,
            relationships=all_relationships,
            files=all_files,
            modules=all_modules,
            variables=all_variables,
            outputs=all_outputs,
            errors=all_errors,
            warnings=all_warnings,
        )

    @staticmethod
    async def read_files_from_directory(directory: str) -> Dict[str, str]:
        files = {}
        ignore_dirs = {
            ".git",
            "node_modules",
            "venv",
            ".cache",
            "dist",
            "build",
            "__pycache__",
            ".terraform",
        }
        ignore_extensions = {
            ".pyc",
            ".exe",
            ".bin",
            ".jpg",
            ".png",
            ".gif",
            ".svg",
            ".ico",
            ".woff",
            ".woff2",
            ".ttf",
            ".eot",
        }

        for root, dirs, filenames in os.walk(directory):
            dirs[:] = [d for d in dirs if d not in ignore_dirs]
            for filename in filenames:
                filepath = os.path.join(root, filename)
                rel_path = os.path.relpath(filepath, directory)
                ext = os.path.splitext(filename)[1].lower()

                if ext in ignore_extensions:
                    continue
                if filename.startswith("."):
                    continue

                try:
                    with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
                        content = f.read()
                    if len(content) > 0:
                        files[rel_path] = content
                except (IOError, UnicodeDecodeError):
                    continue

        return files

    @staticmethod
    async def read_uploaded_files(uploaded_files: Dict[str, bytes]) -> Dict[str, str]:
        files = {}
        for name, content in uploaded_files.items():
            try:
                files[name] = content.decode("utf-8", errors="ignore")
            except (UnicodeDecodeError, AttributeError):
                continue
        return files
