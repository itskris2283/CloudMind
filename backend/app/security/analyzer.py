import json
from typing import List, Dict, Any, Optional
from app.parser.base.base_parser import ParsedResource, ParsedRelationship

_ADMIN_AND_DB_PORTS = {22, 3389, 3306, 5432, 6379, 27017, 9200, 1433, 1521}
_WEB_PORTS = {80, 443, 8080, 8443}
_UNRESOLVED_EXPR_RE = __import__("re").compile(r"(?:\$\{|\b)(?:var|local|data|module)\.[A-Za-z0-9_.-]+")


def _is_unresolved_expr(value: Any) -> bool:
    return isinstance(value, str) and bool(_UNRESOLVED_EXPR_RE.search(value))


class SecurityAnalyzer:
    def analyze(
        self,
        resources: List[ParsedResource],
        relationships: List[ParsedRelationship],
        limit: Optional[int] = 20,
    ) -> Dict[str, Any]:
        risks: List[Dict[str, Any]] = []
        indeterminate: List[Dict[str, Any]] = []
        score = 100
        public_resources = 0
        open_ports_count = 0
        weak_sgs = 0
        unencrypted = 0
        dangerous_policies = 0

        for resource in sorted(resources, key=lambda r: r.name):
            rtype = resource.type.lower()
            props = resource.properties

            if self._is_public(resource):
                public_resources += 1
                risks.append(
                    self._make_risk(
                        severity="high",
                        category="security",
                        title=f"Public resource: {resource.name}",
                        description=f"{resource.name} ({rtype}) is configured for public accessibility",
                        recommendation=f"Restrict access to {resource.name} using security groups, private subnets, or ACLs",
                        resource_name=resource.name,
                        rule_id="TF_AWS_PUBLIC_EXPOSURE",
                        discriminator="public_access",
                        file=resource.file,
                        line=resource.line,
                        property_path=self._public_property_path(resource),
                    )
                )
                score -= 5

            if rtype == "aws_security_group" or "security_group" in rtype:
                sg_risks, sg_indet = self._analyze_security_group_with_uncertainty(resource)
                risks.extend(sg_risks)
                indeterminate.extend(sg_indet)
                weak_sgs += len(sg_risks)
                for r in sg_risks:
                    score -= 7 if r["severity"] == "critical" else (5 if r["severity"] == "high" else 2)

            if rtype in ("aws_s3_bucket", "aws_db_instance", "aws_ebs_volume"):
                enc_risk, enc_indet = self._analyze_encryption_with_uncertainty(resource)
                if enc_risk:
                    unencrypted += 1
                    risks.append(enc_risk)
                    score -= 5 if enc_risk["severity"] == "high" else 3
                if enc_indet:
                    indeterminate.append(enc_indet)

            if "iam" in rtype or "policy" in rtype:
                policy_risks, policy_indet = self._analyze_iam_policy_with_uncertainty(resource)
                risks.extend(policy_risks)
                indeterminate.extend(policy_indet)
                dangerous_policies += len(policy_risks)
                score -= len(policy_risks) * 4

            if "port" in str(props) or "from_port" in props:
                open_ports_count += 1

        score = max(0, score)
        returned_risks = risks[:limit] if limit is not None else risks

        return {
            "score": score,
            "risks": returned_risks,
            "indeterminate": indeterminate,
            "total_risks": len(risks),
            "open_ports": open_ports_count,
            "public_resources": public_resources,
            "weak_security_groups": weak_sgs,
            "unencrypted_storage": unencrypted,
            "hardcoded_secrets": 0,
            "missing_backups": 0,
            "dangerous_policies": dangerous_policies,
            "summary": self._generate_summary(score, risks),
        }

    def analyze_full(
        self,
        resources: List[ParsedResource],
        relationships: List[ParsedRelationship],
    ) -> Dict[str, Any]:
        """Run full security analysis without truncating the findings list."""
        return self.analyze(resources, relationships, limit=None)

    def _public_property_path(self, resource: ParsedResource) -> Optional[str]:
        props = resource.properties
        if props.get("associate_public_ip_address") is True:
            return "associate_public_ip_address"
        if props.get("publicly_accessible") is True:
            return "publicly_accessible"
        if "acl" in props and "public-read" in str(props.get("acl", "")):
            return "acl"
        return None

    def _is_public(self, resource: ParsedResource) -> bool:
        rtype = resource.type.lower()
        props = resource.properties

        if rtype in ("aws_instance", "aws_lb", "aws_alb"):
            if props.get("associate_public_ip_address") is True:
                return True

        if props.get("publicly_accessible") is True:
            return True

        acl = str(props.get("acl", "")).lower()
        if "public-read" in acl:
            return True

        return False

    def _classify_ingress_severity(self, from_port: Any, to_port: Any, protocol: str) -> str:
        proto = str(protocol).lower()
        if proto in ("-1", "all"):
            return "critical"
        try:
            fp = int(from_port)
            tp = int(to_port) if to_port not in (None, "") else fp
        except (TypeError, ValueError):
            return "high"

        if fp == 0 and tp >= 65535:
            return "critical"
        for p in _ADMIN_AND_DB_PORTS:
            if fp <= p <= tp:
                return "critical"
        if fp == 443 and tp == 443:
            return "low"
        if fp == 80 and tp == 80:
            return "medium"
        return "high"

    def _analyze_security_group_with_uncertainty(
        self, resource: ParsedResource
    ) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        risks: List[Dict[str, Any]] = []
        indeterminate: List[Dict[str, Any]] = []
        props = resource.properties
        ingress = props.get("ingress", props.get("ingress_rules", []))
        if isinstance(ingress, dict):
            ingress = [ingress]

        if isinstance(ingress, list):
            for idx, rule in enumerate(ingress):
                if not isinstance(rule, dict):
                    continue
                cidrs_v4 = rule.get("cidr_blocks", rule.get("cidr", []))
                cidrs_v6 = rule.get("ipv6_cidr_blocks", [])

                if _is_unresolved_expr(cidrs_v4) or (
                    isinstance(cidrs_v4, list) and any(_is_unresolved_expr(c) for c in cidrs_v4)
                ) or _is_unresolved_expr(cidrs_v6) or (
                    isinstance(cidrs_v6, list) and any(_is_unresolved_expr(c) for c in cidrs_v6)
                ):
                    indeterminate.append(
                        {
                            "rule_id": "TF_AWS_SG_UNRESTRICTED_INGRESS",
                            "finding_id": f"TF_AWS_SG_UNRESTRICTED_INGRESS::{resource.name}::indeterminate",
                            "resource_name": resource.name,
                            "file": resource.file,
                            "line": resource.line,
                            "property_path": "ingress.cidr_blocks",
                            "reason": "Ingress CIDR blocks depend on unresolved Terraform expression (var/local/data/module).",
                        }
                    )
                    continue

                if isinstance(cidrs_v4, str):
                    cidrs_v4 = [cidrs_v4]
                if isinstance(cidrs_v6, str):
                    cidrs_v6 = [cidrs_v6]

                has_v4_open = isinstance(cidrs_v4, list) and "0.0.0.0/0" in cidrs_v4
                has_v6_open = isinstance(cidrs_v6, list) and "::/0" in cidrs_v6
                if not (has_v4_open or has_v6_open):
                    continue

                from_port = rule.get("from_port", rule.get("port", ""))
                to_port = rule.get("to_port", from_port)
                protocol = rule.get("protocol", "tcp")
                severity = self._classify_ingress_severity(from_port, to_port, str(protocol))
                open_cidrs = []
                if has_v4_open:
                    open_cidrs.append("0.0.0.0/0")
                if has_v6_open:
                    open_cidrs.append("::/0")

                port_desc = f"{from_port}-{to_port}" if str(from_port) != str(to_port) else f"{from_port}"
                discriminator = f"ingress:{protocol}:{from_port}-{to_port}:{','.join(open_cidrs)}"
                risks.append(
                    self._make_risk(
                        severity=severity,
                        category="networking",
                        title=f"Unrestricted ingress on '{resource.name}' ({', '.join(open_cidrs)})",
                        description=(
                            f"Security group {resource.name} permits inbound {protocol} traffic "
                            f"on port(s) {port_desc} from {', '.join(open_cidrs)}"
                        ),
                        recommendation="Restrict ingress CIDR blocks to trusted IP ranges or security group references",
                        resource_name=resource.name,
                        rule_id="TF_AWS_SG_UNRESTRICTED_INGRESS",
                        discriminator=discriminator,
                        file=resource.file,
                        line=resource.line,
                        property_path=f"ingress[{idx}].cidr_blocks" if has_v4_open else f"ingress[{idx}].ipv6_cidr_blocks",
                        evidence=f"ingress protocol={protocol} ports={port_desc} cidrs={open_cidrs}",
                    )
                )
        return risks, indeterminate

    def _analyze_security_group(self, resource: ParsedResource) -> List[Dict[str, Any]]:
        risks, _ = self._analyze_security_group_with_uncertainty(resource)
        return risks

    def _analyze_encryption_with_uncertainty(
        self, resource: ParsedResource
    ) -> tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
        rtype = resource.type.lower()
        props = resource.properties

        if rtype == "aws_db_instance":
            enc = props.get("storage_encrypted")
            if enc is True:
                return None, None
            if _is_unresolved_expr(enc):
                return None, {
                    "rule_id": "TF_AWS_RDS_ENCRYPTION_DISABLED",
                    "finding_id": f"TF_AWS_RDS_ENCRYPTION_DISABLED::{resource.name}::indeterminate",
                    "resource_name": resource.name,
                    "file": resource.file,
                    "line": resource.line,
                    "property_path": "storage_encrypted",
                    "reason": f"storage_encrypted={enc!r} depends on unresolved Terraform expression.",
                }
            severity = "high" if enc is False else "medium"
            return (
                self._make_risk(
                    severity=severity,
                    category="security",
                    title=f"RDS storage encryption not enabled: {resource.name}",
                    description=f"{resource.name} ({rtype}) has storage_encrypted={enc!r}",
                    recommendation=f"Set storage_encrypted = true on {resource.name}",
                    resource_name=resource.name,
                    rule_id="TF_AWS_RDS_ENCRYPTION_DISABLED",
                    discriminator="storage_encrypted",
                    file=resource.file,
                    line=resource.line,
                    property_path="storage_encrypted",
                    evidence=f"storage_encrypted={enc!r}",
                ),
                None,
            )

        if rtype == "aws_ebs_volume":
            enc = props.get("encrypted")
            if enc is True:
                return None, None
            if _is_unresolved_expr(enc):
                return None, {
                    "rule_id": "TF_AWS_EBS_ENCRYPTION_DISABLED",
                    "finding_id": f"TF_AWS_EBS_ENCRYPTION_DISABLED::{resource.name}::indeterminate",
                    "resource_name": resource.name,
                    "file": resource.file,
                    "line": resource.line,
                    "property_path": "encrypted",
                    "reason": f"encrypted={enc!r} depends on unresolved Terraform expression.",
                }
            severity = "high" if enc is False else "medium"
            return (
                self._make_risk(
                    severity=severity,
                    category="security",
                    title=f"EBS volume encryption not enabled: {resource.name}",
                    description=f"{resource.name} ({rtype}) has encrypted={enc!r}",
                    recommendation=f"Set encrypted = true on {resource.name}",
                    resource_name=resource.name,
                    rule_id="TF_AWS_EBS_ENCRYPTION_DISABLED",
                    discriminator="encrypted",
                    file=resource.file,
                    line=resource.line,
                    property_path="encrypted",
                    evidence=f"encrypted={enc!r}",
                ),
                None,
            )

        if rtype == "aws_s3_bucket":
            if "server_side_encryption_configuration" in props:
                return None, None
            return (
                self._make_risk(
                    severity="medium",
                    category="security",
                    title=f"S3 bucket missing inline encryption configuration: {resource.name}",
                    description=f"{resource.name} ({rtype}) does not define server_side_encryption_configuration",
                    recommendation=f"Configure server-side encryption (SSE-S3 or SSE-KMS) for {resource.name}",
                    resource_name=resource.name,
                    rule_id="TF_AWS_S3_ENCRYPTION_UNCONFIGURED",
                    discriminator="server_side_encryption_configuration",
                    file=resource.file,
                    line=resource.line,
                    property_path="server_side_encryption_configuration",
                ),
                None,
            )

        return None, None

    def _analyze_encryption(self, resource: ParsedResource) -> Optional[Dict[str, Any]]:
        risk, _ = self._analyze_encryption_with_uncertainty(resource)
        return risk

    def _analyze_iam_policy_with_uncertainty(
        self, resource: ParsedResource
    ) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        risks: List[Dict[str, Any]] = []
        indeterminate: List[Dict[str, Any]] = []
        props = resource.properties

        for field_name in ("policy", "assume_role_policy", "inline_policy"):
            raw_policy = props.get(field_name)
            if not raw_policy:
                continue

            if _is_unresolved_expr(raw_policy):
                indeterminate.append(
                    {
                        "rule_id": "TF_AWS_IAM_WILDCARD_ALLOW",
                        "finding_id": f"TF_AWS_IAM_WILDCARD_ALLOW::{resource.name}::indeterminate",
                        "resource_name": resource.name,
                        "file": resource.file,
                        "line": resource.line,
                        "property_path": field_name,
                        "reason": f"{field_name} depends on unresolved Terraform expression.",
                    }
                )
                continue

            policy_obj = None
            if isinstance(raw_policy, dict):
                policy_obj = raw_policy
            elif isinstance(raw_policy, str):
                stripped = raw_policy.strip()
                if stripped.startswith("{"):
                    try:
                        policy_obj = json.loads(stripped)
                    except json.JSONDecodeError:
                        try:
                            policy_obj = json.loads(stripped.replace('\\"', '"'))
                        except json.JSONDecodeError:
                            policy_obj = None

            if isinstance(policy_obj, dict):
                statements = policy_obj.get("Statement", [])
                if isinstance(statements, dict):
                    statements = [statements]
                if isinstance(statements, list):
                    for idx, stmt in enumerate(statements):
                        if not isinstance(stmt, dict):
                            continue
                        effect = str(stmt.get("Effect", "")).lower()
                        actions = stmt.get("Action", [])
                        if isinstance(actions, str):
                            actions = [actions]
                        has_wildcard_action = isinstance(actions, list) and any(
                            a in ("*", "*:*") for a in actions
                        )
                        if effect == "allow" and has_wildcard_action:
                            import hashlib

                            raw_sid = stmt.get("Sid")
                            if raw_sid:
                                stmt_key = f"sid:{raw_sid}"
                            else:
                                res_field = stmt.get("Resource", [])
                                if isinstance(res_field, str):
                                    res_field = [res_field]
                                canonical_stmt = json.dumps(
                                    {
                                        "Effect": effect,
                                        "Action": sorted(str(a) for a in actions),
                                        "Resource": sorted(str(r) for r in res_field)
                                        if isinstance(res_field, list)
                                        else str(res_field),
                                    },
                                    sort_keys=True,
                                )
                                stmt_key = "hash:" + hashlib.sha256(
                                    canonical_stmt.encode("utf-8")
                                ).hexdigest()[:12]
                            risks.append(
                                self._make_risk(
                                    severity="high",
                                    category="identity",
                                    title=f"Overly permissive IAM policy: {resource.name}",
                                    description=f"Statement {stmt_key} in {field_name} allows wildcard action(s) {actions}",
                                    recommendation="Apply the principle of least privilege by scoping IAM actions",
                                    resource_name=resource.name,
                                    rule_id="TF_AWS_IAM_WILDCARD_ALLOW",
                                    discriminator=f"{field_name}:{stmt_key}",
                                    file=resource.file,
                                    line=resource.line,
                                    property_path=f"{field_name}.Statement[{idx}].Action",
                                    evidence=f"Effect=Allow Action={sorted(actions) if isinstance(actions, list) else actions}",
                                )
                            )
                continue

            # Fallback heuristic for unparsed HCL/jsonencode strings
            policy_str = str(raw_policy)
            if ("\"*\"" in policy_str or "'*'" in policy_str) and "Allow" in policy_str and "Action" in policy_str:
                risks.append(
                    self._make_risk(
                        severity="high",
                        category="identity",
                        title=f"Overly permissive IAM policy: {resource.name}",
                        description=f"{field_name} appears to contain wildcard actions with Allow effect",
                        recommendation="Apply the principle of least privilege by scoping IAM actions",
                        resource_name=resource.name,
                        rule_id="TF_AWS_IAM_WILDCARD_ALLOW",
                        discriminator=field_name,
                        file=resource.file,
                        line=resource.line,
                        property_path=field_name,
                    )
                )
        return risks, indeterminate

    def _analyze_iam_policy(self, resource: ParsedResource) -> List[Dict[str, Any]]:
        risks, _ = self._analyze_iam_policy_with_uncertainty(resource)
        return risks

    def _make_risk(
        self,
        severity: str,
        category: str,
        title: str,
        description: str,
        recommendation: str,
        resource_name: str,
        rule_id: Optional[str] = None,
        discriminator: Optional[str] = None,
        file: Optional[str] = None,
        line: Optional[int] = None,
        property_path: Optional[str] = None,
        evidence: Optional[str] = None,
    ) -> Dict[str, Any]:
        resolved_rule_id = rule_id or f"CLOUDMIND_{category.upper()}"
        disc = discriminator or property_path or "default"
        finding_id = f"{resolved_rule_id}::{resource_name}::{disc}"
        return {
            "rule_id": resolved_rule_id,
            "finding_id": finding_id,
            "severity": severity,
            "category": category,
            "title": title,
            "description": description,
            "recommendation": recommendation,
            "evidence": evidence or f"Found in resource: {resource_name}",
            "confidence": 0.85,
            "affected_resources": [resource_name],
            "file": file,
            "line": line,
            "property_path": property_path,
            "estimated_effort": "medium" if severity in ("critical", "high") else "low",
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
