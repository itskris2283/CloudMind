import yaml
from typing import Dict, List, Any
from app.parser.base.base_parser import (
    BaseParser,
    ParsedResource,
    ParsedRelationship,
    ParseResult,
)


class KubernetesParser(BaseParser):
    def detect(self, files: Dict[str, str]) -> bool:
        for filename in files:
            if not (filename.endswith(".yaml") or filename.endswith(".yml")):
                continue
            content = files[filename]
            try:
                docs = list(yaml.safe_load_all(content))
                for doc in docs:
                    if isinstance(doc, dict) and "kind" in doc:
                        kind = doc["kind"]
                        if kind in (
                            "Deployment",
                            "Service",
                            "Ingress",
                            "Pod",
                            "ConfigMap",
                            "Secret",
                            "Namespace",
                            "PersistentVolume",
                            "PersistentVolumeClaim",
                            "DaemonSet",
                            "StatefulSet",
                            "Job",
                            "CronJob",
                            "NetworkPolicy",
                            "HorizontalPodAutoscaler",
                            "ServiceAccount",
                            "Role",
                            "RoleBinding",
                            "ClusterRole",
                            "ClusterRoleBinding",
                        ):
                            return True
            except yaml.YAMLError:
                continue
        return False

    async def parse(self, files: Dict[str, str]) -> ParseResult:
        result = ParseResult(project_type="kubernetes")

        for filename, content in files.items():
            if not (filename.endswith(".yaml") or filename.endswith(".yml")):
                continue
            try:
                docs = list(yaml.safe_load_all(content))
                for doc in docs:
                    if isinstance(doc, dict):
                        self._parse_kubernetes_doc(doc, filename, result)
            except yaml.YAMLError as e:
                result.warnings.append(f"Failed to parse {filename}: {str(e)}")
                continue

        self._extract_relationships(result)
        self._generate_summary(result)
        return result

    def _parse_kubernetes_doc(self, doc: dict, filename: str, result: ParseResult):
        kind = doc.get("kind", "Unknown")
        metadata = doc.get("metadata", {})
        name = metadata.get("name", "unknown")
        namespace = metadata.get("namespace", "default")
        spec = doc.get("spec", {})
        labels = metadata.get("labels", {})

        properties = self._extract_properties(kind, spec, doc)
        properties["namespace"] = namespace
        properties["labels"] = labels

        resource = ParsedResource(
            type=f"kubernetes_{kind.lower()}",
            name=name,
            provider="kubernetes",
            file=filename,
            properties=properties,
            tags=labels if isinstance(labels, dict) else {},
        )
        result.resources.append(resource)

    def _extract_properties(self, kind: str, spec: dict, doc: dict) -> dict:
        props = {}
        if kind == "Deployment":
            selector = spec.get("selector", {})
            match_labels = selector.get("matchLabels", {})
            template = spec.get("template", {})
            pod_spec = template.get("spec", {})
            containers = pod_spec.get("containers", [])

            props["replicas"] = spec.get("replicas", 1)
            props["match_labels"] = match_labels
            props["containers"] = [
                {
                    "name": c.get("name", ""),
                    "image": c.get("image", ""),
                    "ports": c.get("ports", []),
                }
                for c in containers
            ]
            if pod_spec.get("serviceAccountName"):
                props["service_account"] = pod_spec["serviceAccountName"]

        elif kind == "Service":
            props["type"] = spec.get("type", "ClusterIP")
            props["ports"] = spec.get("ports", [])
            props["selector"] = spec.get("selector", {})

        elif kind == "Ingress":
            props["rules"] = spec.get("rules", [])
            tls = spec.get("tls", [])
            props["tls"] = tls

        elif kind == "ConfigMap":
            props["data"] = list((spec.get("data", {}) or {}).keys())[:10]
            props["binary_data"] = list((spec.get("binaryData", {}) or {}).keys())[:5]

        elif kind == "Secret":
            props["type"] = spec.get("type", "Opaque")
            props["keys"] = list((spec.get("data", {}) or {}).keys())[:5]

        elif kind in ("PersistentVolume", "PersistentVolumeClaim"):
            props["storage"] = str(
                spec.get("resources", {}).get("requests", {}).get("storage", "")
            )
            props["access_modes"] = spec.get("accessModes", [])

        elif kind == "Namespace":
            pass

        elif kind == "HorizontalPodAutoscaler":
            props["min_replicas"] = spec.get("minReplicas", 1)
            props["max_replicas"] = spec.get("maxReplicas", 1)
            props["target_cpu"] = spec.get("targetCPUUtilizationPercentage", None)

        elif kind == "NetworkPolicy":
            props["policy_types"] = spec.get("policyTypes", [])
            props["ingress_rules"] = len(spec.get("ingress", []))
            props["egress_rules"] = len(spec.get("egress", []))

        return props

    def _extract_relationships(self, result: ParseResult):
        services = [r for r in result.resources if r.type == "kubernetes_service"]
        deployments = [r for r in result.resources if r.type == "kubernetes_deployment"]

        for svc in services:
            selector = svc.properties.get("selector", {})
            for dep in deployments:
                match_labels = dep.properties.get("match_labels", {})
                if (
                    selector
                    and match_labels
                    and self._labels_match(selector, match_labels)
                ):
                    result.relationships.append(
                        ParsedRelationship(
                            source=svc.name,
                            target=dep.name,
                            relationship="routes_to",
                            confidence=0.9,
                        )
                    )

        ingresses = [r for r in result.resources if r.type == "kubernetes_ingress"]
        for ing in ingresses:
            rules = ing.properties.get("rules", [])
            for rule in rules:
                http = rule.get("http", {}) if isinstance(rule, dict) else {}
                paths = http.get("paths", [])
                for path_entry in paths:
                    backend = (
                        path_entry.get("backend", {})
                        if isinstance(path_entry, dict)
                        else {}
                    )
                    svc_name = ""
                    if isinstance(backend, dict):
                        service_ref = backend.get("service", {})
                        if isinstance(service_ref, dict):
                            svc_name = service_ref.get("name", "")
                    if svc_name:
                        result.relationships.append(
                            ParsedRelationship(
                                source=ing.name,
                                target=svc_name,
                                relationship="routes_to",
                                confidence=0.95,
                            )
                        )

    def _labels_match(self, selector: dict, labels: dict) -> bool:
        for key, value in selector.items():
            if labels.get(key) != value:
                return False
        return True

    def _generate_summary(self, result: ParseResult):
        kinds = {}
        for r in result.resources:
            kind = r.type.replace("kubernetes_", "")
            kinds[kind] = kinds.get(kind, 0) + 1
        parts = [f"Detected {len(result.resources)} Kubernetes resources:"]
        for kind, count in sorted(kinds.items(), key=lambda x: -x[1]):
            parts.append(f"  - {kind}: {count}")
        result.summary = "\n".join(parts)
