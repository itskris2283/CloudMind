from typing import Dict, List, Optional
from app.impact.dependency_impact import DependencyImpactAnalyzer
from app.impact.git_loader import GitRevisionLoader
from app.impact.models import (
    AnalysisStatus,
    Diagnostic,
    ImpactReport,
    InfrastructureSnapshot,
)
from app.impact.security_diff import SEVERITY_RANK, SecurityDiffEngine
from app.impact.semantic_diff import SemanticDiffEngine
from app.impact.snapshot import SnapshotBuilder


class ImpactAnalyzer:
    """Orchestrates Git loading, snapshot building, semantic diff, blast radius, and security regression."""

    SCHEMA_VERSION = "1.0"

    def __init__(self) -> None:
        self.snapshot_builder = SnapshotBuilder()
        self.semantic_diff = SemanticDiffEngine()
        self.dependency_impact = DependencyImpactAnalyzer()
        self.security_diff = SecurityDiffEngine()

    async def analyze_git_revisions(
        self,
        repo_path: str,
        base_ref: str,
        head_ref: str,
        scope_path: Optional[str] = None,
        merge_base: bool = False,
        max_files: int = 500,
        max_file_bytes: int = 1_000_000,
        max_total_bytes: int = 10_000_000,
    ) -> ImpactReport:
        loader = GitRevisionLoader(
            repo_path=repo_path,
            max_files=max_files,
            max_file_bytes=max_file_bytes,
            max_total_bytes=max_total_bytes,
        )
        loader.ensure_git_repo()
        norm_scope = loader.normalize_scope_path(scope_path)

        if merge_base:
            base_sha, head_sha = loader.resolve_merge_base(base_ref, head_ref)
            comparison_mode = "merge_base"
        else:
            base_sha = loader.resolve_revision(base_ref)
            head_sha = loader.resolve_revision(head_ref)
            comparison_mode = "exact"

        base_load = loader.load_snapshot_files(base_sha, base_ref, norm_scope)
        head_load = loader.load_snapshot_files(head_sha, head_ref, norm_scope)

        base_snap = await self.snapshot_builder.build_from_git_load(base_load, norm_scope)
        head_snap = await self.snapshot_builder.build_from_git_load(head_load, norm_scope)

        return self.compare_snapshots(
            base_snap,
            head_snap,
            comparison_mode=comparison_mode,
            scope_path=norm_scope,
        )

    async def analyze_file_maps(
        self,
        base_files: Dict[str, str],
        head_files: Dict[str, str],
        base_ref: str = "base",
        head_ref: str = "head",
        scope_path: Optional[str] = None,
    ) -> ImpactReport:
        base_snap = await self.snapshot_builder.build_from_files(
            files=base_files,
            revision_sha=base_ref,
            revision_ref=base_ref,
            scope_path=scope_path,
        )
        head_snap = await self.snapshot_builder.build_from_files(
            files=head_files,
            revision_sha=head_ref,
            revision_ref=head_ref,
            scope_path=scope_path,
        )
        return self.compare_snapshots(
            base_snap,
            head_snap,
            comparison_mode="exact",
            scope_path=scope_path,
        )

    def compare_snapshots(
        self,
        base: InfrastructureSnapshot,
        head: InfrastructureSnapshot,
        comparison_mode: str = "exact",
        scope_path: Optional[str] = None,
    ) -> ImpactReport:
        resource_changes, rel_changes = self.semantic_diff.diff(base, head)
        impacts, affected_set = self.dependency_impact.analyze(base, head, resource_changes)
        regressions = self.security_diff.compare(base, head, impacts)

        # Combine diagnostics & limitations deterministically
        all_diagnostics: List[Diagnostic] = []
        for tag, snap in (("base", base), ("head", head)):
            for d in snap.diagnostics:
                all_diagnostics.append(
                    Diagnostic(
                        code=d.code,
                        severity=d.severity,
                        category=d.category,
                        file=d.file,
                        resource_id=d.resource_id,
                        message=f"[{tag}] {d.message}",
                        compromises_completeness=d.compromises_completeness,
                    )
                )

        limitations = sorted(set(base.limitations) | set(head.limitations))
        if (
            base.status == AnalysisStatus.INCOMPLETE
            or head.status == AnalysisStatus.INCOMPLETE
            or any(d.compromises_completeness for d in all_diagnostics)
        ):
            status = AnalysisStatus.INCOMPLETE
        elif (
            base.status == AnalysisStatus.COMPLETE_WITH_LIMITATIONS
            or head.status == AnalysisStatus.COMPLETE_WITH_LIMITATIONS
            or limitations
        ):
            status = AnalysisStatus.COMPLETE_WITH_LIMITATIONS
        else:
            status = AnalysisStatus.COMPLETE

        added_count = sum(1 for r in resource_changes if r.change_type == "added")
        removed_count = sum(1 for r in resource_changes if r.change_type == "removed")
        modified_count = sum(1 for r in resource_changes if r.change_type == "modified")
        relocated_count = sum(1 for r in resource_changes if r.change_type == "relocated")
        introduced_sec = sum(1 for s in regressions if s.status == "introduced")
        updated_sec = sum(1 for s in regressions if s.status == "updated")
        resolved_sec = sum(1 for s in regressions if s.status == "resolved")
        indet_sec = sum(1 for s in regressions if s.status == "indeterminate") + len(
            getattr(head, "indeterminate_checks", [])
        )

        return ImpactReport(
            schema_version=self.SCHEMA_VERSION,
            analysis={
                "base_revision": base.revision_sha,
                "base_ref": base.revision_ref,
                "head_revision": head.revision_sha,
                "head_ref": head.revision_ref,
                "comparison_mode": comparison_mode,
                "scope": scope_path or ".",
                "format": "terraform",
                "status": status.value,
            },
            summary={
                "added_resources": added_count,
                "removed_resources": removed_count,
                "modified_resources": modified_count,
                "relocated_resources": relocated_count,
                "relationship_changes": len(rel_changes),
                "potentially_affected_resources": len(affected_set),
                "introduced_security_findings": introduced_sec,
                "updated_security_findings": updated_sec,
                "resolved_security_findings": resolved_sec,
                "indeterminate_security_checks": indet_sec,
            },
            resource_changes=resource_changes,
            relationship_changes=rel_changes,
            dependency_impacts=impacts,
            security_regressions=regressions,
            diagnostics=all_diagnostics,
            limitations=limitations,
        )

    @staticmethod
    def exceeds_threshold(report: ImpactReport, fail_on: Optional[str]) -> bool:
        if not fail_on:
            return False
        threshold = SEVERITY_RANK.get(fail_on.lower())
        if threshold is None:
            raise ValueError(f"Invalid severity threshold: {fail_on!r}")
        for reg in report.security_regressions:
            if reg.status not in ("introduced", "updated"):
                continue
            if SEVERITY_RANK.get(reg.severity.lower(), 0) >= threshold:
                return True
        return False
