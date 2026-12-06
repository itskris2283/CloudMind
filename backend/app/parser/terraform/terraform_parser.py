import re
from typing import Dict, List, Optional, Any, Iterable
from app.parser.base.base_parser import (
    BaseParser,
    ParsedResource,
    ParsedRelationship,
    ParseResult,
)

_NON_RESOURCE_PREFIXES = {
    "var",
    "local",
    "data",
    "module",
    "each",
    "count",
    "self",
    "path",
    "terraform",
}


class TerraformParser(BaseParser):
    def detect(self, files: Dict[str, str]) -> bool:
        tf_files = [f for f in files.keys() if f.endswith((".tf", ".tfvars"))]
        return len(tf_files) > 0

    async def parse(self, files: Dict[str, str]) -> ParseResult:
        result = ParseResult(project_type="terraform")
        seen_identities: Dict[str, str] = {}

        for filename in sorted(files.keys()):
            if not filename.endswith((".tf", ".tfvars")):
                continue
            content = files[filename]
            if not content.strip():
                continue

            try:
                import hcl2

                parsed = hcl2.loads(content)
            except ImportError:
                try:
                    parsed = self._fallback_parse(content)
                    result.warnings.append(
                        f"Used regex fallback parser for {filename} because python-hcl2 is unavailable; nested blocks may be incomplete."
                    )
                except Exception as e:
                    result.errors.append(f"Failed to parse {filename}: {str(e)}")
                    continue
            except Exception as e:
                result.errors.append(f"Failed to parse {filename}: {str(e)}")
                continue

            if not isinstance(parsed, dict):
                continue

            line_index = self._index_resource_lines(content)
            self._extract_resources(parsed, result, filename, line_index, seen_identities)
            self._extract_variables(parsed, result)
            self._extract_outputs(parsed, result)
            self._extract_modules(parsed, result)
            self._extract_providers(parsed, result)

        self._extract_relationships(result)
        self._generate_summary(result)
        return result

    def _strip_quotes(self, s: Any) -> Any:
        if isinstance(s, str):
            val = s.strip()
            if (val.startswith('"') and val.endswith('"')) or (
                val.startswith("'") and val.endswith("'")
            ):
                val = val[1:-1].strip()
            return val
        return s

    def _strip_comments_preserve_lines(self, content: str) -> str:
        """Replace HCL comments, strings, and heredocs with spaces while preserving newlines."""
        out: List[str] = []
        i = 0
        n = len(content)
        in_string = False
        escape = False

        while i < n:
            ch = content[i]
            if in_string:
                out.append(ch)
                if escape:
                    escape = False
                elif ch == "\\":
                    escape = True
                elif ch == '"':
                    in_string = False
                i += 1
                continue

            if ch == '"':
                in_string = True
                out.append(ch)
                i += 1
                continue

            # HCL heredoc: <<EOF or <<-EOF
            if ch == "<" and i + 1 < n and content[i + 1] == "<":
                m = re.match(r"<<-?\s*([A-Za-z_][A-Za-z0-9_]*)\s*\r?\n", content[i:])
                if m:
                    delimiter = m.group(1)
                    out.append(" " * (m.end() - 1) + "\n")
                    i += m.end()
                    while i < n:
                        nl = content.find("\n", i)
                        line_end = nl if nl != -1 else n
                        line_text = content[i:line_end].rstrip("\r")
                        if line_text.strip() == delimiter:
                            out.append(" " * len(line_text))
                            if nl != -1:
                                out.append("\n")
                                i = nl + 1
                            else:
                                i = n
                            break
                        out.append(" " * len(line_text))
                        if nl != -1:
                            out.append("\n")
                            i = nl + 1
                        else:
                            i = n
                    continue

            if ch == "#" or (ch == "/" and i + 1 < n and content[i + 1] == "/"):
                while i < n and content[i] != "\n":
                    out.append(" ")
                    i += 1
                continue

            if ch == "/" and i + 1 < n and content[i + 1] == "*":
                out.append("  ")
                i += 2
                while i < n:
                    if content[i] == "*" and i + 1 < n and content[i + 1] == "/":
                        out.append("  ")
                        i += 2
                        break
                    out.append("\n" if content[i] == "\n" else " ")
                    i += 1
                continue

            out.append(ch)
            i += 1

        return "".join(out)

    def _index_resource_lines(self, content: str) -> Dict[tuple, Optional[int]]:
        """Single-pass O(L) indexer mapping (resource_type, resource_name) -> 1-based line number."""
        cleaned = self._strip_comments_preserve_lines(content)
        pattern = re.compile(
            r'(?:^|\n)[ \t]*(?P<kw>resource)\s+"([^"]+)"\s+"([^"]+)"\s*\{',
            re.MULTILINE,
        )
        index: Dict[tuple, Optional[int]] = {}
        prev_pos = 0
        current_line = 1
        for m in pattern.finditer(cleaned):
            kw_start = m.start("kw")
            current_line += cleaned.count("\n", prev_pos, kw_start)
            prev_pos = kw_start
            key = (m.group(2), m.group(3))
            if key in index:
                index[key] = None  # Ambiguous duplicate declaration in same file
            else:
                index[key] = current_line
        return index

    def _extract_resources(
        self,
        parsed: dict,
        result: ParseResult,
        filename: str,
        line_index: Dict[tuple, Optional[int]],
        seen_identities: Dict[str, str],
    ):
        raw_resources = parsed.get("resource", [])
        if isinstance(raw_resources, list):
            for resource_list in raw_resources:
                if isinstance(resource_list, dict):
                    for provider_type, resources in resource_list.items():
                        self._process_resource_group(
                            provider_type, resources, result, filename, line_index, seen_identities
                        )
        elif isinstance(raw_resources, dict):
            for provider_type, resources in raw_resources.items():
                self._process_resource_group(
                    provider_type, resources, result, filename, line_index, seen_identities
                )

    def _process_resource_group(
        self,
        provider_type: str,
        resources: Any,
        result: ParseResult,
        filename: str,
        line_index: Dict[tuple, Optional[int]],
        seen_identities: Dict[str, str],
    ):
        provider_type = self._strip_quotes(provider_type)
        if not isinstance(resources, dict):
            return

        for name, attrs in resources.items():
            name = self._strip_quotes(name)
            canonical_name = (
                f"{provider_type}.{name}"
                if not name.startswith(f"{provider_type}.")
                else name
            )
            short_name = (
                name[len(provider_type) + 1 :]
                if name.startswith(f"{provider_type}.")
                else name
            )
            provider = (
                provider_type.split("_")[0] if "_" in provider_type else provider_type
            )
            cleaned_attrs = (
                self._clean_properties(attrs) if isinstance(attrs, dict) else {}
            )
            line = line_index.get((provider_type, short_name))

            if canonical_name in seen_identities:
                prev_file = seen_identities[canonical_name]
                result.warnings.append(
                    f"Duplicate resource identity '{canonical_name}' in {filename} (previously defined in {prev_file})"
                )
            else:
                seen_identities[canonical_name] = filename

            resource = ParsedResource(
                type=f"{provider_type}",
                name=canonical_name,
                provider=provider,
                file=filename,
                line=line,
                properties=cleaned_attrs,
                tags=self._extract_tags(cleaned_attrs),
            )
            result.resources.append(resource)

    def _extract_variables(self, parsed: dict, result: ParseResult):
        variables = parsed.get("variable", [])
        items = variables if isinstance(variables, list) else [variables]
        for var_map in items:
            if not isinstance(var_map, dict):
                continue
            for name, attrs in var_map.items():
                name = self._strip_quotes(name)
                cleaned = self._clean_properties(attrs) if isinstance(attrs, dict) else {}
                result.variables.append(
                    {
                        "name": name,
                        "type": str(cleaned.get("type", "string")),
                        "default": cleaned.get("default", None),
                        "description": cleaned.get("description", ""),
                    }
                )

    def _extract_outputs(self, parsed: dict, result: ParseResult):
        outputs = parsed.get("output", [])
        items = outputs if isinstance(outputs, list) else [outputs]
        for out_map in items:
            if not isinstance(out_map, dict):
                continue
            for name, attrs in out_map.items():
                name = self._strip_quotes(name)
                cleaned = self._clean_properties(attrs) if isinstance(attrs, dict) else {}
                result.outputs.append(
                    {
                        "name": name,
                        "description": cleaned.get("description", ""),
                        "value": str(cleaned.get("value", "")),
                    }
                )

    def _extract_modules(self, parsed: dict, result: ParseResult):
        modules = parsed.get("module", [])
        items = modules if isinstance(modules, list) else [modules]
        for mod_map in items:
            if not isinstance(mod_map, dict):
                continue
            for name, attrs in mod_map.items():
                name = self._strip_quotes(name)
                cleaned = self._clean_properties(attrs) if isinstance(attrs, dict) else {}
                result.modules.append(
                    {
                        "name": name,
                        "source": cleaned.get("source", ""),
                        "version": cleaned.get("version", ""),
                    }
                )

    def _extract_providers(self, parsed: dict, result: ParseResult):
        providers = parsed.get("provider", [])
        items = providers if isinstance(providers, list) else [providers]
        for prov_map in items:
            if not isinstance(prov_map, dict):
                continue
            for name, attrs in prov_map.items():
                name = self._strip_quotes(name)
                cleaned = self._clean_properties(attrs) if isinstance(attrs, dict) else {}
                result.files.append(
                    {
                        "type": "provider",
                        "name": name,
                        "properties": cleaned,
                    }
                )

    def _iter_strings(self, value: Any) -> Iterable[str]:
        if isinstance(value, str):
            yield value
        elif isinstance(value, dict):
            for v in value.values():
                yield from self._iter_strings(v)
        elif isinstance(value, list):
            for item in value:
                yield from self._iter_strings(item)

    def _extract_relationships(self, result: ParseResult):
        known_resources = {r.name for r in result.resources}
        ref_pattern = re.compile(
            r"(?<![a-zA-Z0-9_])([a-zA-Z][a-zA-Z0-9_]*)\.([a-zA-Z][a-zA-Z0-9_]*)(?:\.[a-zA-Z0-9_]+)*"
        )

        for resource in result.resources:
            seen: set = set()

            # Explicit depends_on references
            depends_on = resource.properties.get("depends_on")
            if isinstance(depends_on, list):
                for dep_str in self._iter_strings(depends_on):
                    for target_type, target_name in ref_pattern.findall(dep_str):
                        if target_type in _NON_RESOURCE_PREFIXES:
                            continue
                        target_canonical = f"{target_type}.{target_name}"
                        if (
                            target_canonical in known_resources
                            and target_canonical != resource.name
                            and (target_canonical, "depends_on") not in seen
                        ):
                            seen.add((target_canonical, "depends_on"))
                            seen.add((target_canonical, "references"))
                            result.relationships.append(
                                ParsedRelationship(
                                    source=resource.name,
                                    target=target_canonical,
                                    relationship="depends_on",
                                    confidence=1.0,
                                    evidence=f"{resource.name} explicitly depends_on {target_canonical}",
                                )
                            )

            # Implicit attribute references
            for s in self._iter_strings(resource.properties):
                for target_type, target_name in ref_pattern.findall(s):
                    if target_type in _NON_RESOURCE_PREFIXES:
                        continue
                    target_canonical = f"{target_type}.{target_name}"
                    if (
                        target_canonical in known_resources
                        and target_canonical != resource.name
                        and (target_canonical, "references") not in seen
                    ):
                        seen.add((target_canonical, "references"))
                        result.relationships.append(
                            ParsedRelationship(
                                source=resource.name,
                                target=target_canonical,
                                relationship="references",
                                confidence=0.9,
                                evidence=f"{resource.name} references {target_canonical}",
                            )
                        )

    def _clean_value(self, value: Any) -> Any:
        if isinstance(value, str):
            return self._strip_quotes(value)
        if isinstance(value, (int, float, bool)) or value is None:
            return value
        if isinstance(value, list):
            return [self._clean_value(v) for v in value]
        if isinstance(value, dict):
            return self._clean_properties(value)
        return str(value)

    def _clean_properties(self, attrs: dict) -> dict:
        cleaned = {}
        for key, value in attrs.items():
            if key == "__is_block__":
                continue
            k = self._strip_quotes(key)
            cleaned[k] = self._clean_value(value)
        return cleaned

    def _extract_tags(self, attrs: Any) -> Dict[str, str]:
        if not isinstance(attrs, dict):
            return {}
        tags = attrs.get("tags", {})
        if isinstance(tags, dict):
            return {
                str(self._strip_quotes(k)): str(self._strip_quotes(v))
                for k, v in tags.items()
            }
        return {}

    def _generate_summary(self, result: ParseResult):
        resource_types: Dict[str, int] = {}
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
        resources_dict: Dict[str, Any] = {}
        for provider_type, name, body in resource_blocks:
            provider_type = self._strip_quotes(provider_type)
            name = self._strip_quotes(name)
            if provider_type not in resources_dict:
                resources_dict[provider_type] = {}
            resources_dict[provider_type][name] = self._parse_properties(body)
        if resources_dict:
            result["resource"].append(resources_dict)

        var_blocks = re.findall(r'variable\s+"([^"]+)"\s*{([^}]*)}', content, re.DOTALL)
        variables_dict = {}
        for name, body in var_blocks:
            name = self._strip_quotes(name)
            variables_dict[name] = self._parse_properties(body)
        if variables_dict:
            result["variable"].append(variables_dict)

        output_blocks = re.findall(
            r'output\s+"([^"]+)"\s*{([^}]*)}', content, re.DOTALL
        )
        outputs_dict = {}
        for name, body in output_blocks:
            name = self._strip_quotes(name)
            outputs_dict[name] = self._parse_properties(body)
        if outputs_dict:
            result["output"].append(outputs_dict)

        return result

    def _parse_properties(self, body: str) -> dict:
        props: Dict[str, Any] = {}
        for match in re.finditer(r'(\w+)\s*=\s*"([^"]*)"', body):
            props[match.group(1)] = match.group(2)
        for match in re.finditer(r"(\w+)\s*=\s*(\d+)", body):
            props[match.group(1)] = int(match.group(2))
        for match in re.finditer(r"(\w+)\s*=\s*(true|false)", body, re.IGNORECASE):
            props[match.group(1)] = match.group(2).lower() == "true"
        return props
