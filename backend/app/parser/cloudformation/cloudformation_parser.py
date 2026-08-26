import json
import yaml
from typing import Dict, List, Any
from app.parser.base.base_parser import (
    BaseParser,
    ParsedResource,
    ParsedRelationship,
    ParseResult,
)


class CloudFormationParser(BaseParser):
    def detect(self, files: Dict[str, str]) -> bool:
        for filename in files:
            lower = filename.lower()
            if (
                lower.endswith(".json")
                or lower.endswith(".yaml")
                or lower.endswith(".yml")
            ):
                content = files[filename]
                try:
                    data = json.loads(content)
                except (json.JSONDecodeError, ValueError):
                    try:
                        data = yaml.safe_load(content)
                    except yaml.YAMLError:
                        continue

                if isinstance(data, dict):
                    aws_template_format = data.get("AWSTemplateFormatVersion")
                    resources = data.get("Resources")
                    if aws_template_format or (
                        resources and isinstance(resources, dict)
                    ):
                        return True
        return False

    async def parse(self, files: Dict[str, str]) -> ParseResult:
        result = ParseResult(project_type="cloudformation")

        for filename, content in files.items():
            lower = filename.lower()
            if not (
                lower.endswith(".json")
                or lower.endswith(".yaml")
                or lower.endswith(".yml")
            ):
                continue

            try:
                data = json.loads(content)
            except (json.JSONDecodeError, ValueError):
                try:
                    data = yaml.safe_load(content)
                except yaml.YAMLError:
                    continue

            if not isinstance(data, dict):
                continue

            self._parse_template(data, filename, result)

        self._generate_summary(result)
        return result

    def _parse_template(self, data: dict, filename: str, result: ParseResult):
        resources = data.get("Resources", {})
        parameters = data.get("Parameters", {})
        outputs = data.get("Outputs", {})
        conditions = data.get("Conditions", {})
        mappings = data.get("Mappings", {})

        for param_name, param_attrs in parameters.items():
            if isinstance(param_attrs, dict):
                result.variables.append(
                    {
                        "name": param_name,
                        "type": param_attrs.get("Type", "String"),
                        "default": param_attrs.get("Default", None),
                        "description": param_attrs.get("Description", ""),
                    }
                )

        for logical_id, resource_attrs in resources.items():
            if not isinstance(resource_attrs, dict):
                continue
            resource_type = resource_attrs.get("Type", "Unknown")
            properties = resource_attrs.get("Properties", {})
            props = {}
            if isinstance(properties, dict):
                for key, value in properties.items():
                    if isinstance(value, (str, int, float, bool)):
                        props[key] = value
                    elif isinstance(value, list):
                        props[key] = [str(v) for v in value[:5]]
                    else:
                        props[key] = str(value)[:200]

            resource = ParsedResource(
                type=resource_type.split("::")[-1].lower()
                if "::" in resource_type
                else resource_type,
                name=logical_id,
                provider="aws",
                file=filename,
                properties=props,
                tags=self._extract_tags(properties),
            )
            result.resources.append(resource)

            depends_on = resource_attrs.get("DependsOn", [])
            if isinstance(depends_on, str):
                depends_on = [depends_on]
            if isinstance(depends_on, list):
                for dep in depends_on:
                    result.relationships.append(
                        ParsedRelationship(
                            source=logical_id,
                            target=dep,
                            relationship="depends_on",
                            confidence=1.0,
                        )
                    )

        for output_name, output_attrs in outputs.items():
            if isinstance(output_attrs, dict):
                result.outputs.append(
                    {
                        "name": output_name,
                        "description": output_attrs.get("Description", ""),
                        "value": str(output_attrs.get("Value", "")),
                    }
                )

    def _extract_tags(self, properties: Any) -> Dict[str, str]:
        if not isinstance(properties, dict):
            return {}
        tags = properties.get("Tags", [])
        if isinstance(tags, list):
            return {
                str(t.get("Key", "")): str(t.get("Value", ""))
                for t in tags
                if isinstance(t, dict)
            }
        return {}

    def _generate_summary(self, result: ParseResult):
        result.summary = f"CloudFormation: {len(result.resources)} resources, {len(result.variables)} parameters, {len(result.outputs)} outputs"
