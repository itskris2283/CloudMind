from typing import List, Dict, Any
from app.parser.base.base_parser import ParsedResource, ParsedRelationship


class SecurityAnalyzer:
    def analyze(
        self, resources: List[ParsedResource], relationships: List[ParsedRelationship]
    ) -> Dict[str, Any]:
        risks = []
        score = 100
        public_resources = 0
        open_ports_count = 0
        weak_sgs = 0
        unencrypted = 0
        dangerous_policies = 0

        for resource in resources:
            rtype = resource.type.lower()
            props = resource.properties

            if self._is_public(resource):
                public_resources += 1
                risks.append(
                    self._make_risk(
                        "high",
                        "security",
                        f"Public resource: {resource.name}",
                        f"{resource.name} ({rtype}) is publicly accessible",
                        f"Restrict access to {resource.name} using security groups or network ACLs",
                        resource.name,
                    )
                )
                score -= 5

            if rtype == "aws_security_group" or "security_group" in rtype:
                sg_risks = self._analyze_security_group(resource)
                risks.extend(sg_risks)
                weak_sgs += len(sg_risks)
                score -= len(sg_risks) * 5

            if "ssl" not in str(props).lower() and "encrypt" not in str(props).lower():
                if rtype in ("aws_s3_bucket", "aws_db_instance", "aws_ebs_volume"):
                    unencrypted += 1
                    risks.append(
                        self._make_risk(
                            "medium",
                            "security",
                            f"Unencrypted storage: {resource.name}",
                            f"{resource.name} ({rtype}) does not appear to have encryption enabled",
                            f"Enable encryption for {resource.name}",
                            resource.name,
                        )
                    )
                    score -= 3

            if "iam" in rtype or "policy" in rtype:
                policy_risks = self._analyze_iam_policy(resource)
                risks.extend(policy_risks)
                dangerous_policies += len(policy_risks)
                score -= len(policy_risks) * 4

            if "port" in str(props) or "from_port" in props:
                open_ports_count += 1

        score = max(0, score)

        return {
            "score": score,
            "risks": risks[:20],
            "open_ports": open_ports_count,
            "public_resources": public_resources,
            "weak_security_groups": weak_sgs,
            "unencrypted_storage": unencrypted,
            "hardcoded_secrets": 0,
            "missing_backups": 0,
            "dangerous_policies": dangerous_policies,
            "summary": self._generate_summary(score, risks),
        }

    def _is_public(self, resource: ParsedResource) -> bool:
        rtype = resource.type.lower()
        props = resource.properties

        if rtype == "aws_instance" or rtype == "aws_lb" or rtype == "aws_lb":
            if props.get("associate_public_ip_address") == True:
                return True

        if "ingress" in str(props) and "0.0.0.0/0" in str(props):
            return True

        if "publicly_accessible" in props and props["publicly_accessible"] == True:
            return True

        if "acl" in str(props).lower() and "public-read" in str(props):
            return True

        return False

    def _analyze_security_group(self, resource: ParsedResource) -> List[Dict[str, Any]]:
        risks = []
        props = resource.properties
        ingress = props.get("ingress", props.get("ingress_rules", []))

        if isinstance(ingress, list):
            for rule in ingress:
                if isinstance(rule, dict):
                    cidr = rule.get("cidr_blocks", rule.get("cidr", ""))
                    from_port = rule.get("from_port", rule.get("port", ""))
                    to_port = rule.get("to_port", from_port)

                    if isinstance(cidr, list) and "0.0.0.0/0" in cidr:
                        risks.append(
                            self._make_risk(
                                "critical",
                                "networking",
                                f"Security group '{resource.name}' allows all traffic (0.0.0.0/0)",
                                f"Port {from_port}-{to_port} is open to the internet",
                                "Restrict the CIDR block to specific IP ranges",
                                resource.name,
                            )
                        )
        return risks

    def _analyze_iam_policy(self, resource: ParsedResource) -> List[Dict[str, Any]]:
        risks = []
        props = resource.properties

        policy_str = str(props)
        if "*" in policy_str and ("Action" in policy_str or "action" in policy_str):
            if "Effect" in policy_str and "Allow" in policy_str:
                risks.append(
                    self._make_risk(
                        "high",
                        "identity",
                        f"Overly permissive IAM policy: {resource.name}",
                        "IAM policy contains wildcard actions with Allow effect",
                        "Apply the principle of least privilege",
                        resource.name,
                    )
                )
        return risks

    def _make_risk(
        self,
        severity: str,
        category: str,
        title: str,
        description: str,
        recommendation: str,
        resource_name: str,
    ) -> Dict[str, Any]:
        return {
            "severity": severity,
            "category": category,
            "title": title,
            "description": description,
            "recommendation": recommendation,
            "evidence": f"Found in resource: {resource_name}",
            "confidence": 0.85,
            "affected_resources": [resource_name],
            "estimated_effort": "medium" if severity == "high" else "low",
        }

    def _generate_summary(self, score: float, risks: List[Dict]) -> str:
        critical = sum(1 for r in risks if r["severity"] == "critical")
        high = sum(1 for r in risks if r["severity"] == "high")

        if score >= 90:
            return f"Security posture is strong (Score: {score}/100). {critical} critical, {high} high severity issues."
        elif score >= 70:
            return f"Security posture needs improvement (Score: {score}/100). {critical} critical, {high} high severity issues."
        else:
            return f"Security posture requires immediate attention (Score: {score}/100). {critical} critical, {high} high severity issues."
