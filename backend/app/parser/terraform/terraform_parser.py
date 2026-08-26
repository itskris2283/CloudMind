import re
from typing import Dict, List, Optional, Any
from app.parser.base.base_parser import (
    BaseParser,
    ParsedResource,
    ParsedRelationship,
    ParseResult,
)


class TerraformParser(BaseParser):
    def detect(self, files: Dict[str, str]) -> bool:
        tf_files = [f for f in files.keys() if f.endswith((".tf", ".tfvars"))]
        return len(tf_files) > 0

    async def parse(self, files: Dict[str, str]) -> ParseResult:
        result = ParseResult(project_type="terraform")
        all_content = "\n".join(files.values())

        try:
            import hcl2

            parsed = hcl2.loads(all_content)
        except Exception:
            try:
                parsed = self._fallback_parse(all_content)
            except Exception as e:
                result.errors.append(f"Failed to parse Terraform: {str(e)}")
                return result

        self._extract_resources(parsed, result, files)
        self._extract_variables(parsed, result)
        self._extract_outputs(parsed, result)
        self._extract_modules(parsed, result)
        self._extract_providers(parsed, result)
        self._extract_relationships(result, all_content)
        self._generate_summary(result)

        return result

    def _extract_resources(
        self, parsed: dict, result: ParseResult, files: Dict[str, str]
    ):
        raw_resources = parsed.get("resource", [])
        if isinstance(raw_resources, list):
            for resource_list in raw_resources:
                for provider_type, resources in resource_list.items():
                    self._process_resource_group(
                        provider_type, resources, result, files
                    )
        elif isinstance(raw_resources, dict):
            for provider_type, resources in raw_resources.items():
                self._process_resource_group(provider_type, resources, result, files)

    def _process_resource_group(
        self,
        provider_type: str,
        resources: Any,
        result: ParseResult,
        files: Dict[str, str],
    ):
        if isinstance(resources, dict):
            for name, attrs in resources.items():
                resource = ParsedResource(
                    type=f"{provider_type}",
                    name=name,
                    provider=provider_type.split("_")[0]
                    if "_" in provider_type
                    else provider_type,
                    properties=self._clean_properties(attrs)
                    if isinstance(attrs, dict)
                    else {},
                    tags=self._extract_tags(attrs),
                )
                result.resources.append(resource)

    def _extract_variables(self, parsed: dict, result: ParseResult):
        variables = parsed.get("variable", [])
        if isinstance(variables, list):
            for var_list in variables:
                for name, attrs in var_list.items():
                    result.variables.append(
                        {
                            "name": name,
                            "type": str(attrs.get("type", "string"))
                            if isinstance(attrs, dict)
                            else "unknown",
                            "default": attrs.get("default", None)
                            if isinstance(attrs, dict)
                            else None,
                            "description": attrs.get("description", "")
                            if isinstance(attrs, dict)
                            else "",
                        }
                    )
        elif isinstance(variables, dict):
            for name, attrs in variables.items():
                result.variables.append(
                    {
                        "name": name,
                        "type": str(attrs.get("type", "string"))
                        if isinstance(attrs, dict)
                        else "unknown",
                        "default": attrs.get("default", None)
                        if isinstance(attrs, dict)
                        else None,
                        "description": attrs.get("description", "")
                        if isinstance(attrs, dict)
                        else "",
                    }
                )

    def _extract_outputs(self, parsed: dict, result: ParseResult):
        outputs = parsed.get("output", [])
        if isinstance(outputs, list):
            for output_list in outputs:
                for name, attrs in output_list.items():
                    result.outputs.append(
                        {
                            "name": name,
                            "description": attrs.get("description", "")
                            if isinstance(attrs, dict)
                            else "",
                            "value": str(attrs.get("value", ""))
                            if isinstance(attrs, dict)
                            else "",
                        }
                    )
        elif isinstance(outputs, dict):
            for name, attrs in outputs.items():
                result.outputs.append(
                    {
                        "name": name,
                        "description": attrs.get("description", "")
                        if isinstance(attrs, dict)
                        else "",
                        "value": str(attrs.get("value", ""))
                        if isinstance(attrs, dict)
                        else "",
                    }
                )

    def _extract_modules(self, parsed: dict, result: ParseResult):
        modules = parsed.get("module", [])
        if isinstance(modules, list):
            for mod_list in modules:
                for name, attrs in mod_list.items():
                    result.modules.append(
                        {
                            "name": name,
                            "source": attrs.get("source", "")
                            if isinstance(attrs, dict)
                            else "",
                            "version": attrs.get("version", "")
                            if isinstance(attrs, dict)
                            else "",
                        }
                    )
        elif isinstance(modules, dict):
            for name, attrs in modules.items():
                result.modules.append(
                    {
                        "name": name,
                        "source": attrs.get("source", "")
                        if isinstance(attrs, dict)
                        else "",
                        "version": attrs.get("version", "")
                        if isinstance(attrs, dict)
                        else "",
                    }
                )

    def _extract_providers(self, parsed: dict, result: ParseResult):
        providers = parsed.get("provider", [])
        if isinstance(providers, list):
            for prov_list in providers:
                for name, attrs in prov_list.items():
                    result.files.append(
                        {
                            "type": "provider",
                            "name": name,
                            "properties": attrs if isinstance(attrs, dict) else {},
                        }
                    )

    def _extract_relationships(self, result: ParseResult, content: str):
        resource_refs = re.findall(
            r"\$\{?(\w+\.[a-zA-Z0-9_-]+\.[a-zA-Z0-9_-]+)\}?", content
        )
        for ref in resource_refs:
            parts = ref.split(".")
            if len(parts) >= 3:
                source_type = f"{parts[0]}_{parts[1]}"
                target_name = ".".join(parts[2:])
                for resource in result.resources:
                    if target_name in resource.name:
                        result.relationships.append(
                            ParsedRelationship(
                                source=ref,
                                target=resource.name,
                                relationship="references",
                                confidence=0.9,
                                evidence=f"Found reference: {ref}",
                            )
                        )

        var_refs = re.findall(r"var\.([a-zA-Z0-9_-]+)", content)
        for var_name in var_refs:
            for var in result.variables:
                if var["name"] == var_name:
                    result.relationships.append(
                        ParsedRelationship(
                            source=f"variable.{var_name}",
                            target=f"resource.{var_name}",
                            relationship="used_by",
                            confidence=0.8,
                            evidence=f"Variable reference: var.{var_name}",
                        )
                    )

    def _clean_properties(self, attrs: dict) -> dict:
        cleaned = {}
        for key, value in attrs.items():
            if isinstance(value, (str, int, float, bool)):
                cleaned[key] = value
            elif isinstance(value, list):
                cleaned[key] = [str(v) for v in value[:5]]
            elif isinstance(value, dict):
                cleaned[key] = {k: str(v) for k, v in list(value.items())[:10]}
            else:
                cleaned[key] = str(value)[:200]
        return cleaned

    def _extract_tags(self, attrs: Any) -> Dict[str, str]:
        if not isinstance(attrs, dict):
            return {}
        tags = attrs.get("tags", {})
        if isinstance(tags, dict):
            return {str(k): str(v) for k, v in tags.items()}
        return {}

    def _generate_summary(self, result: ParseResult):
        resource_types = {}
        for r in result.resources:
            t = r.type
            resource_types[t] = resource_types.get(t, 0) + 1

        summary_parts = [
            f"Detected {len(result.resources)} resources across {len(resource_types)} types:"
        ]
        for rtype, count in sorted(resource_types.items(), key=lambda x: -x[1])[:10]:
            summary_parts.append(f"  - {rtype}: {count}")
        result.summary = "\n".join(summary_parts)

    def _fallback_parse(self, content: str) -> dict:
        result = {
            "resource": [],
            "variable": [],
            "output": [],
            "module": [],
            "provider": [],
        }

        resource_blocks = re.findall(
            r'resource\s+"([^"]+)"\s+"([^"]+)"\s*{([^}]*)}', content, re.DOTALL
        )
        resources_dict = {}
        for provider_type, name, body in resource_blocks:
            if provider_type not in resources_dict:
                resources_dict[provider_type] = {}
            resources_dict[provider_type][name] = self._parse_properties(body)
        if resources_dict:
            result["resource"].append(resources_dict)

        var_blocks = re.findall(r'variable\s+"([^"]+)"\s*{([^}]*)}', content, re.DOTALL)
        variables_dict = {}
        for name, body in var_blocks:
            variables_dict[name] = self._parse_properties(body)
        if variables_dict:
            result["variable"].append(variables_dict)

        output_blocks = re.findall(
            r'output\s+"([^"]+)"\s*{([^}]*)}', content, re.DOTALL
        )
        outputs_dict = {}
        for name, body in output_blocks:
            outputs_dict[name] = self._parse_properties(body)
        if outputs_dict:
            result["output"].append(outputs_dict)

        return result

    def _parse_properties(self, body: str) -> dict:
        props = {}
        for match in re.finditer(r'(\w+)\s*=\s*"([^"]*)"', body):
            props[match.group(1)] = match.group(2)
        for match in re.finditer(r"(\w+)\s*=\s*(\d+)", body):
            props[match.group(1)] = int(match.group(2))
        for match in re.finditer(r"(\w+)\s*=\s*(true|false)", body, re.IGNORECASE):
            props[match.group(1)] = match.group(2).lower() == "true"
        return props
