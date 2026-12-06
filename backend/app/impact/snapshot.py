import posixpath
import re
from collections import defaultdict
from typing import Any, Dict, List, Optional
from app.impact.git_loader import GitLoadResult
from app.impact.models import (
    AnalysisStatus,
    Diagnostic,
    InfrastructureSnapshot,
    SnapshotRelationship,
    SnapshotResource,
)
from app.parser.base.base_parser import ParsedRelationship, ParsedResource
from app.parser.terraform.terraform_parser import TerraformParser
from app.security.analyzer import SecurityAnalyzer

_UNRESOLVED_EXPR_RE = re.compile(r"\b(var|local|data|module)\.[A-Za-z0-9_.-]+")


def _scope_for_file(file_path: str) -> str:
    dirname = posixpath.dirname(file_path.replace("\\", "/"))
    if not dirname or dirname == ".":
        return "root"
    return f"dir:{dirname}"


def _make_identity(scope: str, resource_name: str) -> str:
    return f"{scope}::{resource_name}"


class SnapshotBuilder:
    """Builds an in-memory InfrastructureSnapshot from Terraform files without DB/LLM dependencies."""

    def __init__(self) -> None:
        self.tf_parser = TerraformParser()
        self.security_analyzer = SecurityAnalyzer()

    async def build_from_git_load(
        self,
        load_result: GitLoadResult,
        scope_path: Optional[str] = None,
    ) -> InfrastructureSnapshot:
        return await self.build_from_files(
            files=load_result.files,
            revision_sha=load_result.revision_sha,
            revision_ref=load_result.revision_ref,
            scope_path=scope_path,
            initial_diagnostics=list(load_result.diagnostics),
            initial_incomplete=load_result.incomplete,
        )

    async def build_from_files(
        self,
        files: Dict[str, str],
        revision_sha: str,
        revision_ref: str,
        scope_path: Optional[str] = None,
        initial_diagnostics: Optional[List[Diagnostic]] = None,
        initial_incomplete: bool = False,
    ) -> InfrastructureSnapshot:
        diagnostics: List[Diagnostic] = list(initial_diagnostics or [])
        incomplete = initial_incomplete
        limitations: List[str] = []

        # Group files by directory (Terraform module/root scope)
        files_by_scope: Dict[str, Dict[str, str]] = defaultdict(dict)
        for path, content in sorted(files.items()):
            scope = _scope_for_file(path)
            files_by_scope[scope][path] = content

        resources: Dict[str, SnapshotResource] = {}
        relationships: List[SnapshotRelationship] = []
        all_findings: List[Dict[str, Any]] = []
        all_indeterminate: List[Dict[str, Any]] = []
        scores: List[float] = []

        has_modules = False
        has_dynamic_meta = False
        has_tfvars = any(p.endswith(".tfvars") for p in files.keys())

        for scope in sorted(files_by_scope.keys()):
            scope_files = files_by_scope[scope]
            parse_result = await self.tf_parser.parse(scope_files)

            if parse_result.errors:
                incomplete = True
                for err in parse_result.errors:
                    diagnostics.append(
                        Diagnostic(
                            code="TERRAFORM_PARSE_ERROR",
                            severity="error",
                            category="parser",
                            message=err,
                            compromises_completeness=True,
                        )
                    )

            for warn in parse_result.warnings:
                comp = "Duplicate resource identity" in warn
                if comp:
                    incomplete = True
                diagnostics.append(
                    Diagnostic(
                        code="DUPLICATE_RESOURCE_IDENTITY" if comp else "PARSER_WARNING",
                        severity="warning",
                        category="parser",
                        message=warn,
                        compromises_completeness=comp,
                    )
                )

            if parse_result.modules:
                has_modules = True
                diagnostics.append(
                    Diagnostic(
                        code="UNRESOLVED_MODULE_BLOCKS",
                        severity="info",
                        category="limitation",
                        message=(
                            f"Scope '{scope}' declares {len(parse_result.modules)} module block(s); "
                            "external/nested module expansion is not performed by static analysis."
                        ),
                        compromises_completeness=False,
                    )
                )

            scope_parsed_resources: List[ParsedResource] = []
            for r in parse_result.resources:
                identity = _make_identity(scope, r.name)
                if identity in resources:
                    incomplete = True
                    diagnostics.append(
                        Diagnostic(
                            code="DUPLICATE_RESOURCE_IDENTITY",
                            severity="error",
                            category="identity",
                            file=r.file,
                            resource_id=identity,
                            message=f"Duplicate resource identity {identity} in scope '{scope}'.",
                            compromises_completeness=True,
                        )
                    )
                    continue

                if any(k in r.properties for k in ("count", "for_each", "dynamic")):
                    has_dynamic_meta = True

                # Surface unresolved var/local/data/module references
                props_str = str(r.properties)
                if _UNRESOLVED_EXPR_RE.search(props_str):
                    diagnostics.append(
                        Diagnostic(
                            code="UNRESOLVED_EXPRESSION",
                            severity="info",
                            category="limitation",
                            file=r.file,
                            resource_id=identity,
                            message=f"{identity} contains var/local/data/module expressions evaluated statically without runtime values.",
                            compromises_completeness=False,
                        )
                    )

                resources[identity] = SnapshotResource(
                    identity=identity,
                    scope=scope,
                    type=r.type,
                    name=r.name,
                    provider=r.provider,
                    file=r.file,
                    line=r.line,
                    properties=r.properties,
                    tags=r.tags,
                )
                scope_parsed_resources.append(
                    ParsedResource(
                        type=r.type,
                        name=identity,
                        provider=r.provider,
                        file=r.file,
                        line=r.line,
                        properties=r.properties,
                        module=scope,
                        region=r.region,
                        tags=r.tags,
                        description=r.description,
                    )
                )

            scope_parsed_rels: List[ParsedRelationship] = []
            for rel in parse_result.relationships:
                src_id = _make_identity(scope, rel.source)
                tgt_id = _make_identity(scope, rel.target)
                if src_id in resources and tgt_id in resources:
                    relationships.append(
                        SnapshotRelationship(
                            source=src_id,
                            target=tgt_id,
                            relationship=rel.relationship,
                            confidence=rel.confidence,
                            evidence=rel.evidence,
                        )
                    )
                    scope_parsed_rels.append(
                        ParsedRelationship(
                            source=src_id,
                            target=tgt_id,
                            relationship=rel.relationship,
                            confidence=rel.confidence,
                            evidence=rel.evidence,
                        )
                    )

            if scope_parsed_resources:
                sec = self.security_analyzer.analyze_full(
                    scope_parsed_resources, scope_parsed_rels
                )
                scores.append(sec["score"])
                for finding in sec["risks"]:
                    res_id = (
                        finding["affected_resources"][0]
                        if finding.get("affected_resources")
                        else ""
                    )
                    finding["resource_identity"] = res_id
                    all_findings.append(finding)
                for indet in sec.get("indeterminate", []):
                    indet["resource_identity"] = indet.get("resource_name", "")
                    all_indeterminate.append(indet)

        if has_modules:
            limitations.append(
                "Nested Terraform module blocks are not expanded; module internals and outputs are excluded."
            )
        if has_dynamic_meta:
            limitations.append(
                "Terraform count/for_each/dynamic meta-arguments are analyzed as static resource blocks without runtime expansion."
            )
        if has_tfvars:
            limitations.append(
                "Terraform .tfvars files are detected in scope, but variable values from .tfvars are not substituted into .tf expressions."
            )

        if incomplete:
            status = AnalysisStatus.INCOMPLETE
        elif limitations or any(d.severity == "info" and d.category == "limitation" for d in diagnostics):
            status = AnalysisStatus.COMPLETE_WITH_LIMITATIONS
        else:
            status = AnalysisStatus.COMPLETE

        avg_score = round(sum(scores) / len(scores), 2) if scores else 100.0
        relationships.sort(key=lambda r: (r.source, r.target, r.relationship))
        all_findings.sort(key=lambda f: f.get("finding_id", ""))

        return InfrastructureSnapshot(
            revision_sha=revision_sha,
            revision_ref=revision_ref,
            scope_path=scope_path,
            format="terraform",
            resources=resources,
            relationships=relationships,
            security_findings=all_findings,
            indeterminate_checks=all_indeterminate,
            security_score=avg_score,
            diagnostics=diagnostics,
            status=status,
            limitations=limitations,
        )
