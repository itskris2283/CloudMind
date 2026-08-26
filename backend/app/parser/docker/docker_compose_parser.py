import yaml
from typing import Dict, List, Any
from app.parser.base.base_parser import (
    BaseParser,
    ParsedResource,
    ParsedRelationship,
    ParseResult,
)


class DockerComposeParser(BaseParser):
    def detect(self, files: Dict[str, str]) -> bool:
        for filename in files:
            if filename.lower() in (
                "docker-compose.yml",
                "docker-compose.yaml",
                "compose.yml",
                "compose.yaml",
            ):
                return True
        return False

    async def parse(self, files: Dict[str, str]) -> ParseResult:
        result = ParseResult(project_type="docker_compose")

        compose_file = None
        for filename in files:
            if filename.lower() in (
                "docker-compose.yml",
                "docker-compose.yaml",
                "compose.yml",
                "compose.yaml",
            ):
                compose_file = files[filename]
                break

        if not compose_file:
            result.errors.append("No docker-compose file found")
            return result

        try:
            parsed = yaml.safe_load(compose_file)
        except yaml.YAMLError as e:
            result.errors.append(f"Failed to parse docker-compose: {str(e)}")
            return result

        if not parsed or not isinstance(parsed, dict):
            result.errors.append("Empty or invalid docker-compose file")
            return result

        services = parsed.get("services", {})
        networks = parsed.get("networks", {})
        volumes = parsed.get("volumes", {})
        configs = parsed.get("configs", {})
        secrets = parsed.get("secrets", {})

        for name, svc in services.items():
            if not isinstance(svc, dict):
                continue
            resource = ParsedResource(
                type="docker_service",
                name=name,
                provider="docker",
                properties={
                    "image": svc.get("image", ""),
                    "ports": svc.get("ports", []),
                    "restart": svc.get("restart", "no"),
                    "depends_on": svc.get("depends_on", []),
                },
            )
            result.resources.append(resource)

            depends = svc.get("depends_on", [])
            if isinstance(depends, list):
                for dep in depends:
                    dep_name = (
                        dep
                        if isinstance(dep, str)
                        else (dep.get("service", "") if isinstance(dep, dict) else "")
                    )
                    if dep_name:
                        result.relationships.append(
                            ParsedRelationship(
                                source=name,
                                target=dep_name,
                                relationship="depends_on",
                                confidence=1.0,
                            )
                        )

        for name in networks or {}:
            result.resources.append(
                ParsedResource(type="docker_network", name=name, provider="docker")
            )

        for name in volumes or {}:
            result.resources.append(
                ParsedResource(type="docker_volume", name=name, provider="docker")
            )

        self._generate_summary(result)
        return result

    def _generate_summary(self, result: ParseResult):
        service_count = sum(1 for r in result.resources if r.type == "docker_service")
        result.summary = f"Detected {service_count} services, {sum(1 for r in result.resources if r.type == 'docker_network')} networks, {sum(1 for r in result.resources if r.type == 'docker_volume')} volumes"
