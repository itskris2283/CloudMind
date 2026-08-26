import yaml
from typing import Dict, List
from app.parser.base.base_parser import BaseParser, ParsedResource, ParseResult
from app.parser.kubernetes.kubernetes_parser import KubernetesParser


class HelmParser(BaseParser):
    def detect(self, files: Dict[str, str]) -> bool:
        has_chart = any(f.endswith("Chart.yaml") for f in files)
        has_values = any(f.endswith("values.yaml") for f in files)
        has_templates = any("templates/" in f for f in files)
        return has_chart or (has_values and has_templates)

    async def parse(self, files: Dict[str, str]) -> ParseResult:
        result = ParseResult(project_type="helm")

        chart_content = None
        for filename, content in files.items():
            if filename.endswith("Chart.yaml"):
                chart_content = content
                break

        values = {}
        for filename, content in files.items():
            if filename.endswith("values.yaml"):
                try:
                    values = yaml.safe_load(content) or {}
                except yaml.YAMLError:
                    continue

        if chart_content:
            try:
                chart = yaml.safe_load(chart_content)
                if isinstance(chart, dict):
                    result.resources.append(
                        ParsedResource(
                            type="helm_chart",
                            name=chart.get("name", "unknown"),
                            provider="helm",
                            properties={
                                "version": chart.get("version", ""),
                                "app_version": chart.get("appVersion", ""),
                                "description": chart.get("description", ""),
                                "api_version": chart.get("apiVersion", ""),
                                "dependencies": chart.get("dependencies", []),
                            },
                        )
                    )
            except yaml.YAMLError as e:
                result.warnings.append(f"Failed to parse Chart.yaml: {str(e)}")

        template_files = {
            f: content for f, content in files.items() if "templates/" in f
        }
        if template_files:
            k8s_parser = KubernetesParser()
            try:
                k8s_result = await k8s_parser.parse(template_files)
                result.resources.extend(k8s_result.resources)
                result.relationships.extend(k8s_result.relationships)
                result.warnings.extend(k8s_result.warnings)
            except Exception as e:
                result.warnings.append(f"Failed to parse templates: {str(e)}")

        result.summary = f"Helm chart: {len(result.resources)} resources"
        return result
