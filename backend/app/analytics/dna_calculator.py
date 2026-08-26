from typing import List, Dict, Any


class DNACalculator:
    def calculate(
        self, resources: List, relationships: List, security: Dict[str, Any]
    ) -> Dict[str, float]:
        if not resources:
            return self._empty_dna()

        security_score = security.get("score", 50) if security else 50
        scalability = self._calculate_scalability(resources)
        availability = self._calculate_availability(resources)
        networking = self._calculate_networking(resources)
        maintainability = self._calculate_maintainability(resources)
        cost_efficiency = self._calculate_cost_efficiency(resources)
        performance = self._calculate_performance(resources, relationships)
        automation = self._calculate_automation(resources)
        monitoring = self._calculate_monitoring(resources)
        documentation = self._calculate_documentation(resources)
        reliability = (availability + security_score) / 2
        disaster_recovery = self._calculate_disaster_recovery(resources)
        operational_readiness = (monitoring + automation + documentation) / 3

        overall = round(
            (
                security_score * 0.15
                + scalability * 0.12
                + availability * 0.12
                + reliability * 0.10
                + networking * 0.08
                + performance * 0.08
                + automation * 0.08
                + maintainability * 0.07
                + documentation * 0.07
                + monitoring * 0.05
                + cost_efficiency * 0.05
                + disaster_recovery * 0.03
            )
        )

        level = self._get_level(overall)

        return {
            "security": round(security_score),
            "scalability": round(scalability),
            "availability": round(availability),
            "reliability": round(reliability),
            "networking": round(networking),
            "performance": round(performance),
            "automation": round(automation),
            "maintainability": round(maintainability),
            "documentation": round(documentation),
            "monitoring": round(monitoring),
            "cost_efficiency": round(cost_efficiency),
            "disaster_recovery": round(disaster_recovery),
            "operational_readiness": round(operational_readiness),
            "overall": overall,
            "level": level,
        }

    def _calculate_scalability(self, resources: List) -> float:
        score = 50
        resource_types = [
            r.type.lower() if hasattr(r, "type") else r.get("type", "").lower()
            for r in resources
        ]

        if any("autoscaling" in t or "auto_scaling" in t for t in resource_types):
            score += 20
        if any("lb" in t or "load_balancer" in t for t in resource_types):
            score += 10
        if any("elasticache" in t or "redis" in t for t in resource_types):
            score += 5
        if any("cloudfront" in t or "cdn" in t for t in resource_types):
            score += 5
        if any("sqs" in t or "queue" in t for t in resource_types):
            score += 5
        if any("lambda" in t for t in resource_types):
            score += 5
        if any(
            "ecs" in t or "eks" in t or "kubernetes_deployment" in t
            for t in resource_types
        ):
            score += 10
        if any("dynamodb" in t for t in resource_types):
            score += 5

        return min(100, score)

    def _calculate_availability(self, resources: List) -> float:
        score = 50
        resource_types = [
            r.type.lower() if hasattr(r, "type") else r.get("type", "").lower()
            for r in resources
        ]

        if any("lb" in t or "load_balancer" in t for t in resource_types):
            score += 15
        if any("autoscaling" in t for t in resource_types):
            score += 10
        if any("multi_az" in t for t in resource_types):
            score += 10
        if any("elasticache" in t or "redis" in t for t in resource_types):
            score += 5
        if any("rds" in t for t in resource_types):
            score += 5
        if any("s3" in t for t in resource_types):
            score += 5
        if any("backup" in t for t in resource_types):
            score += 5
        if any("health_check" in t for t in resource_types):
            score += 5

        return min(100, score)

    def _calculate_networking(self, resources: List) -> float:
        score = 50
        resource_types = [
            r.type.lower() if hasattr(r, "type") else r.get("type", "").lower()
            for r in resources
        ]

        if any("vpc" in t for t in resource_types):
            score += 15
        if any("subnet" in t for t in resource_types):
            score += 10
        if any("route_table" in t for t in resource_types):
            score += 5
        if any("internet_gateway" in t or "igw" in t for t in resource_types):
            score += 5
        if any("nat" in t for t in resource_types):
            score += 5
        if any("security_group" in t for t in resource_types):
            score += 5
        if any("nacl" in t or "network_acl" in t for t in resource_types):
            score += 5

        return min(100, score)

    def _calculate_maintainability(self, resources: List) -> float:
        score = 60
        total = len(resources)
        if total > 50:
            score -= 10
        if total > 100:
            score -= 15

        if resources and hasattr(resources[0], "tags"):
            tagged = sum(1 for r in resources if r.tags)
            if tagged > 0:
                score += 10 * (tagged / total)

        return max(10, min(100, score))

    def _calculate_cost_efficiency(self, resources: List) -> float:
        score = 70

        for r in resources:
            rtype = r.type.lower() if hasattr(r, "type") else r.get("type", "").lower()
            props = (
                r.properties if hasattr(r, "properties") else r.get("properties", {})
            )

            if "serverless" in rtype or rtype == "aws_lambda_function":
                score += 2
            elif rtype == "aws_instance":
                instance_type = str(props.get("instance_type", ""))
                if "xlarge" in instance_type or ".12xlarge" in instance_type:
                    score -= 5
                elif "large" in instance_type:
                    score -= 2

        return max(10, min(100, score))

    def _calculate_performance(self, resources: List, relationships: List) -> float:
        score = 60
        if relationships:
            score += min(20, len(relationships) // 2)
        if resources:
            score += min(20, len(resources))
        return min(100, score)

    def _calculate_automation(self, resources: List) -> float:
        if not resources:
            return 50
        return 75

    def _calculate_monitoring(self, resources: List) -> float:
        score = 40
        resource_types = [
            r.type.lower() if hasattr(r, "type") else r.get("type", "").lower()
            for r in resources
        ]

        if any("cloudwatch" in t or "monitor" in t for t in resource_types):
            score += 20
        if any("log" in t for t in resource_types):
            score += 10
        if any("alarm" in t for t in resource_types):
            score += 10
        if any("dashboard" in t for t in resource_types):
            score += 10
        if any("tracing" in t or "xray" in t for t in resource_types):
            score += 10

        return min(100, score)

    def _calculate_documentation(self, resources: List) -> float:
        score = 40
        for r in resources:
            desc = (
                r.description if hasattr(r, "description") else r.get("description", "")
            )
            if desc:
                score += 1
        return min(100, score + 20)

    def _calculate_disaster_recovery(self, resources: List) -> float:
        score = 30
        resource_types = [
            r.type.lower() if hasattr(r, "type") else r.get("type", "").lower()
            for r in resources
        ]

        if any("backup" in t for t in resource_types):
            score += 15
        if any("snapshot" in t for t in resource_types):
            score += 10
        if any("replication" in t or "replica" in t for t in resource_types):
            score += 10
        if any("multi_az" in t for t in resource_types):
            score += 10
        if any("failover" in t for t in resource_types):
            score += 10
        if any("s3" in t for t in resource_types):
            score += 5

        return min(100, score)

    def _get_level(self, score: float) -> str:
        if score >= 95:
            return "Elite"
        elif score >= 90:
            return "Excellent"
        elif score >= 80:
            return "Production Ready"
        elif score >= 70:
            return "Needs Improvement"
        elif score >= 60:
            return "High Risk"
        else:
            return "Critical"

    def _empty_dna(self) -> Dict[str, float]:
        return {
            k: 0
            for k in [
                "security",
                "scalability",
                "availability",
                "reliability",
                "networking",
                "performance",
                "automation",
                "maintainability",
                "documentation",
                "monitoring",
                "cost_efficiency",
                "disaster_recovery",
                "operational_readiness",
            ]
        } | {"overall": 0, "level": "No Data"}
