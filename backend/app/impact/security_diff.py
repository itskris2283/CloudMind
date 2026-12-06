from typing import Any, Dict, List
from app.impact.models import (
    DependencyImpact,
    InfrastructureSnapshot,
    SecurityRegression,
)
from app.impact.redaction import redact_value

SEVERITY_RANK = {
    "critical": 4,
    "high": 3,
    "medium": 2,
    "low": 1,
    "informational": 0,
    "info": 0,
}

_STATUS_ORDER = {"introduced": 0, "updated": 1, "indeterminate": 2, "resolved": 3, "unchanged": 4}


def _safe_evidence(finding: Dict[str, Any]) -> str:
    raw = str(finding.get("evidence", ""))
    path = str(finding.get("property_path") or "")
    sanitized, _ = redact_value(path, raw)
    return str(sanitized)


class SecurityDiffEngine:
    """Compares complete security finding sets across two InfrastructureSnapshots."""

    def compare(
        self,
        base: InfrastructureSnapshot,
        head: InfrastructureSnapshot,
        dependency_impacts: List[DependencyImpact],
    ) -> List[SecurityRegression]:
        base_map: Dict[str, Dict[str, Any]] = {
            f["finding_id"]: f for f in base.security_findings if "finding_id" in f
        }
        head_map: Dict[str, Dict[str, Any]] = {
            f["finding_id"]: f for f in head.security_findings if "finding_id" in f
        }
        head_indet_by_rule_res: Dict[tuple, Dict[str, Any]] = {
            (c.get("rule_id", ""), c.get("resource_identity", "")): c
            for c in getattr(head, "indeterminate_checks", [])
        }
        base_indet_by_rule_res: Dict[tuple, Dict[str, Any]] = {
            (c.get("rule_id", ""), c.get("resource_identity", "")): c
            for c in getattr(base, "indeterminate_checks", [])
        }

        consumers_by_origin: Dict[str, List[str]] = {}
        for imp in dependency_impacts:
            all_c = [c.identity for c in imp.direct_consumers] + [
                c.identity for c in imp.indirect_consumers
            ]
            consumers_by_origin[imp.origin_identity] = all_c

        regressions: List[SecurityRegression] = []
        all_ids = sorted(set(base_map.keys()) | set(head_map.keys()))

        for fid in all_ids:
            in_b = fid in base_map
            in_h = fid in head_map

            if not in_b and in_h:
                fh = head_map[fid]
                res_id = fh.get("resource_identity") or (
                    fh.get("affected_resources", [""])[0]
                )
                was_indet = (fh.get("rule_id", ""), res_id) in base_indet_by_rule_res
                regressions.append(
                    SecurityRegression(
                        finding_id=fid,
                        rule_id=fh.get("rule_id", "UNKNOWN"),
                        status="introduced",
                        severity=fh.get("severity", "medium"),
                        previous_severity="indeterminate" if was_indet else None,
                        resource_identity=res_id,
                        title=fh.get("title", ""),
                        description=fh.get("description", ""),
                        recommendation=fh.get("recommendation", ""),
                        file=fh.get("file"),
                        line=fh.get("line"),
                        property_path=fh.get("property_path"),
                        previous_evidence=(
                            "Previously indeterminate (unresolved expression)" if was_indet else None
                        ),
                        current_evidence=_safe_evidence(fh),
                        downstream_consumers=consumers_by_origin.get(res_id, []),
                        limitation=(
                            "Previously indeterminate in base snapshot; now statically verifiable."
                            if was_indet
                            else None
                        ),
                    )
                )
            elif in_b and not in_h:
                fb = base_map[fid]
                res_id = fb.get("resource_identity") or (
                    fb.get("affected_resources", [""])[0]
                )
                now_indet = head_indet_by_rule_res.get((fb.get("rule_id", ""), res_id))
                if now_indet is not None:
                    # Do NOT mark a confirmed finding as resolved when it became indeterminate
                    regressions.append(
                        SecurityRegression(
                            finding_id=fid,
                            rule_id=fb.get("rule_id", "UNKNOWN"),
                            status="indeterminate",
                            severity="indeterminate",
                            previous_severity=fb.get("severity", "medium"),
                            resource_identity=res_id,
                            title=f"Indeterminate check (previously {fb.get('severity', 'medium')}): {fb.get('title', '')}",
                            description=now_indet.get(
                                "reason",
                                "Configuration became dynamically parameterized and cannot be statically verified.",
                            ),
                            recommendation=fb.get("recommendation", ""),
                            file=now_indet.get("file") or fb.get("file"),
                            line=now_indet.get("line") or fb.get("line"),
                            property_path=now_indet.get("property_path") or fb.get("property_path"),
                            previous_evidence=_safe_evidence(fb),
                            current_evidence=now_indet.get("reason"),
                            downstream_consumers=consumers_by_origin.get(res_id, []),
                            limitation="Cannot confirm remediation because head value is an unresolved Terraform expression.",
                        )
                    )
                else:
                    regressions.append(
                        SecurityRegression(
                            finding_id=fid,
                            rule_id=fb.get("rule_id", "UNKNOWN"),
                            status="resolved",
                            severity=fb.get("severity", "medium"),
                            previous_severity=fb.get("severity", "medium"),
                            resource_identity=res_id,
                            title=fb.get("title", ""),
                            description=fb.get("description", ""),
                            recommendation=fb.get("recommendation", ""),
                            file=fb.get("file"),
                            line=fb.get("line"),
                            property_path=fb.get("property_path"),
                            previous_evidence=_safe_evidence(fb),
                            current_evidence=None,
                            downstream_consumers=consumers_by_origin.get(res_id, []),
                        )
                    )
            else:
                fb = base_map[fid]
                fh = head_map[fid]
                prev_sev = fb.get("severity", "medium")
                curr_sev = fh.get("severity", "medium")
                prev_ev = _safe_evidence(fb)
                curr_ev = _safe_evidence(fh)

                # Line or file movement alone does not make a finding "updated"
                if prev_sev != curr_sev or prev_ev != curr_ev:
                    res_id = fh.get("resource_identity") or (
                        fh.get("affected_resources", [""])[0]
                    )
                    regressions.append(
                        SecurityRegression(
                            finding_id=fid,
                            rule_id=fh.get("rule_id", "UNKNOWN"),
                            status="updated",
                            severity=curr_sev,
                            previous_severity=prev_sev,
                            resource_identity=res_id,
                            title=fh.get("title", ""),
                            description=fh.get("description", ""),
                            recommendation=fh.get("recommendation", ""),
                            file=fh.get("file"),
                            line=fh.get("line"),
                            property_path=fh.get("property_path"),
                            previous_evidence=prev_ev,
                            current_evidence=curr_ev,
                            downstream_consumers=consumers_by_origin.get(res_id, []),
                        )
                    )

        regressions.sort(
            key=lambda r: (
                _STATUS_ORDER.get(r.status, 99),
                -SEVERITY_RANK.get(r.severity.lower(), 0),
                r.finding_id,
            )
        )
        return regressions
