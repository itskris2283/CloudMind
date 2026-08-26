import re
from typing import Dict, List
from app.parser.base.base_parser import BaseParser, ParsedResource, ParseResult


class DockerfileParser(BaseParser):
    def detect(self, files: Dict[str, str]) -> bool:
        return any(
            f.lower() == "dockerfile" or f.endswith(".dockerfile") for f in files
        )

    async def parse(self, files: Dict[str, str]) -> ParseResult:
        result = ParseResult(project_type="dockerfile")

        for filename, content in files.items():
            if filename.lower() == "dockerfile" or filename.endswith(".dockerfile"):
                self._parse_dockerfile(filename, content, result)

        if not result.resources:
            result.errors.append("No Dockerfiles found to parse")

        return result

    def _parse_dockerfile(self, filename: str, content: str, result: ParseResult):
        lines = content.split("\n")
        instructions = []

        for i, line in enumerate(lines):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue

            match = re.match(r"^([A-Z]+)\s+(.*)", stripped, re.IGNORECASE)
            if match:
                instructions.append(
                    {
                        "instruction": match.group(1).upper(),
                        "value": match.group(2),
                        "line": i + 1,
                    }
                )

        base_image = None
        stages = []
        env_vars = {}

        for instr in instructions:
            if instr["instruction"] == "FROM":
                base_image = instr["value"].split(" AS ")[0].strip()
                stage_name = (
                    instr["value"].split(" AS ")[-1].strip()
                    if " AS " in instr["value"]
                    else None
                )
                stages.append(stage_name or f"stage_{len(stages)}")
            elif instr["instruction"] == "ENV":
                parts = instr["value"].split(None, 1)
                if len(parts) == 2:
                    env_vars[parts[0]] = parts[1]

        resource = ParsedResource(
            type="docker_image",
            name=filename,
            provider="docker",
            properties={
                "base_image": base_image or "unknown",
                "stages": stages,
                "env_vars": env_vars,
                "instruction_count": len(instructions),
            },
        )
        result.resources.append(resource)

        result.summary = f"Dockerfile {filename}: base image {base_image or 'unknown'}, {len(stages)} stage(s), {len(instructions)} instructions"
