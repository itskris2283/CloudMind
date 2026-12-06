import json
from typing import Any, List
from app.impact.models import ImpactReport


def _md_escape(value: Any) -> str:
    """Escape untrusted configuration strings for Markdown prose."""
    s = str(value)
    s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    s = s.replace("`", "'").replace("[", "\\[").replace("]", "\\]")
    s = s.replace("|", "\\|").replace("@", "\\@")
    s = s.replace("\r", " ").replace("\n", " ")
    return s


def _md_code(value: Any) -> str:
    """Sanitize untrusted strings for inline backtick code spans."""
    s = str(value).replace("`", "'").replace("\r", " ").replace("\n", " ")
    return s


def _format_loc(file: Any, line: Any) -> str:
    if not file:
        return "unknown"
    if line is not None:
        return f"{_md_code(file)}:{line}"
    return f"{_md_code(file)} (line unavailable)"


def format_json(report: ImpactReport) -> str:
    return json.dumps(report.to_dict(), indent=2)


def format_markdown(report: ImpactReport, max_items: int = 50) -> str:
    a = report.analysis
    s = report.summary
    lines: List[str] = [
        "# CloudMind Impact Report",
        "",
        "## Analysis Metadata",
        f"- **Base revision:** `{_md_code(a.get('base_ref'))}` (resolved: `{_md_code(a.get('base_revision', ''))}`)",
        f"- **Head revision:** `{_md_code(a.get('head_ref'))}` (resolved: `{_md_code(a.get('head_revision', ''))}`)",
        f"- **Comparison mode:** `{_md_escape(a.get('comparison_mode'))}`",
        f"- **Scope:** `{_md_escape(a.get('scope'))}`",
        f"- **Analysis status:** `{_md_escape(a.get('status'))}`",
        "",
        "## Change Summary",
        f"- **Added resources:** {s.get('added_resources', 0)}",
        f"- **Removed resources:** {s.get('removed_resources', 0)}",
        f"- **Modified resources:** {s.get('modified_resources', 0)}",
        f"- **Relocated resources:** {s.get('relocated_resources', 0)}",
        f"- **Dependency relationship changes:** {s.get('relationship_changes', 0)}",
        f"- **Potentially affected downstream resources:** {s.get('potentially_affected_resources', 0)}",
        f"- **Introduced security findings:** {s.get('introduced_security_findings', 0)}",
        f"- **Updated security findings:** {s.get('updated_security_findings', 0)}",
        f"- **Resolved security findings:** {s.get('resolved_security_findings', 0)}",
        "",
    ]

    # Resource Changes
    lines.append("## Resource Changes")
    if not report.resource_changes:
        lines.append("No semantic resource changes detected.")
    else:
        shown = report.resource_changes[:max_items]
        for rc in shown:
            loc = _format_loc(rc.current_file or rc.previous_file, rc.current_line or rc.previous_line)
            lines.append(f"### `{_md_escape(rc.identity)}` ({rc.change_type.upper()})")
            lines.append(f"- **Source:** `{loc}`")
            if rc.change_type == "relocated":
                lines.append(
                    f"- **Moved from:** `{_format_loc(rc.previous_file, rc.previous_line)}` "
                    f"to `{_format_loc(rc.current_file, rc.current_line)}`"
                )
            if rc.attribute_changes:
                lines.append("- **Changed attributes:**")
                for ac in rc.attribute_changes[:max_items]:
                    lines.append(
                        f"  - `{_md_code(ac.path)}` ({ac.change_type}): "
                        f"`{_md_code(ac.previous)}` -> `{_md_code(ac.current)}`"
                    )
                if len(rc.attribute_changes) > max_items:
                    lines.append(
                        f"  - *... {len(rc.attribute_changes) - max_items} more attribute change(s) omitted from display*"
                    )
            lines.append("")
        if len(report.resource_changes) > max_items:
            lines.append(
                f"*Displayed {max_items} of {len(report.resource_changes)} resource changes.*"
            )
    lines.append("")

    # Relationship Changes
    if report.relationship_changes:
        lines.append("## Dependency Relationship Changes")
        for rel in report.relationship_changes[:max_items]:
            lines.append(
                f"- **{rel.change_type.upper()}:** `{_md_escape(rel.source)}` "
                f"--[{_md_escape(rel.relationship)}]--> `{_md_escape(rel.target)}`"
            )
        if len(report.relationship_changes) > max_items:
            lines.append(
                f"*Displayed {max_items} of {len(report.relationship_changes)} relationship changes.*"
            )
        lines.append("")

    # Blast Radius
    lines.append("## Blast Radius (Downstream Dependency Impact)")
    impacts_with_consumers = [i for i in report.dependency_impacts if i.total_affected > 0]
    if not impacts_with_consumers:
        lines.append("No downstream consumer dependencies identified for changed resources.")
    else:
        for imp in impacts_with_consumers[:max_items]:
            lines.append(
                f"### Origin: `{_md_escape(imp.origin_identity)}` "
                f"({imp.origin_change_type}, {imp.total_affected} potentially affected, max depth {imp.max_depth})"
            )
            if imp.note:
                lines.append(f"- *Note:* {_md_escape(imp.note)}")
            if imp.direct_consumers:
                lines.append("- **Direct consumers (depth 1):**")
                for c in imp.direct_consumers[:max_items]:
                    path_str = " -> ".join(_md_escape(p) for p in c.path)
                    lines.append(f"  - `{_md_escape(c.identity)}` (`{path_str}`, graph: {c.graph_source})")
            if imp.indirect_consumers:
                lines.append("- **Indirect consumers (depth >= 2):**")
                for c in imp.indirect_consumers[:max_items]:
                    path_str = " -> ".join(_md_escape(p) for p in c.path)
                    lines.append(
                        f"  - `{_md_escape(c.identity)}` (depth {c.depth}, `{path_str}`, graph: {c.graph_source})"
                    )
            lines.append("")
    lines.append("")

    # Security Regressions
    lines.append("## Security Findings Delta")
    if not report.security_regressions:
        lines.append("No introduced, updated, or resolved security findings.")
    else:
        for reg in report.security_regressions[:max_items]:
            loc = _format_loc(reg.file, reg.line)
            lines.append(
                f"### [{reg.status.upper()}] {reg.severity.upper()}: {_md_escape(reg.title)}"
            )
            lines.append(f"- **Rule ID:** `{_md_code(reg.rule_id)}`")
            lines.append(f"- **Resource:** `{_md_code(reg.resource_identity)}`")
            lines.append(f"- **Source:** `{loc}`")
            if reg.property_path:
                lines.append(f"- **Property:** `{_md_code(reg.property_path)}`")
            if reg.previous_evidence:
                lines.append(f"- **Previous evidence:** `{_md_code(reg.previous_evidence)}`")
            if reg.current_evidence:
                lines.append(f"- **Current evidence:** `{_md_code(reg.current_evidence)}`")
            lines.append(f"- **Explanation:** {_md_escape(reg.description)}")
            lines.append(f"- **Recommendation:** {_md_escape(reg.recommendation)}")
            if reg.downstream_consumers:
                consumers_str = ", ".join(f"`{_md_escape(c)}`" for c in reg.downstream_consumers[:10])
                lines.append(f"- **Potentially related downstream consumers:** {consumers_str}")
            lines.append("")
        if len(report.security_regressions) > max_items:
            lines.append(
                f"*Displayed {max_items} of {len(report.security_regressions)} security finding changes.*"
            )
    lines.append("")

    # Diagnostics and Limitations
    lines.append("## Diagnostics & Limitations")
    if not report.diagnostics and not report.limitations:
        lines.append("No diagnostics or known limitations recorded for this analysis.")
    else:
        for lim in report.limitations:
            lines.append(f"- **Limitation:** {_md_escape(lim)}")
        for diag in report.diagnostics[:max_items]:
            loc = f" (`{_md_escape(diag.file)}`)" if diag.file else ""
            lines.append(
                f"- **[{diag.severity.upper()}] `{_md_escape(diag.code)}`{loc}:** {_md_escape(diag.message)}"
            )
        if len(report.diagnostics) > max_items:
            lines.append(
                f"*Displayed {max_items} of {len(report.diagnostics)} diagnostic(s).*"
            )

    lines.append("")
    lines.append(
        "> *Static analysis note: Dependency impact and security findings reflect parsed configuration structure only "
        "and do not prove runtime network reachability, resource replacement, or deployment safety.*"
    )
    return "\n".join(lines)
