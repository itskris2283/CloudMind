from typing import List, Dict, Any, Optional


class ReportGenerator:
    @staticmethod
    def generate_dna_report(dna: Dict[str, Any]) -> str:
        text = "# Infrastructure DNA Report\n\n"
        categories = [
            ("Security", dna.get("security", 0)),
            ("Scalability", dna.get("scalability", 0)),
            ("Availability", dna.get("availability", 0)),
            ("Performance", dna.get("performance", 0)),
            ("Cost Efficiency", dna.get("cost_efficiency", 0)),
            ("Maintainability", dna.get("maintainability", 0)),
            ("Documentation", dna.get("documentation", 0)),
            ("Automation", dna.get("automation", 0)),
            ("Monitoring", dna.get("monitoring", 0)),
            ("Disaster Recovery", dna.get("disaster_recovery", 0)),
        ]

        text += f"**Overall Score:** {dna.get('overall', 0)}/100\n"
        text += f"**Level:** {dna.get('level', 'Unknown')}\n\n"
        text += "## Category Scores\n\n"

        for name, score in categories:
            bar = "█" * (score // 10) + "░" * (10 - score // 10)
            text += f"**{name}:** {score}/100\n"
            text += f"`{bar}`\n\n"

        return text

    @staticmethod
    def generate_security_report(security: Dict[str, Any]) -> str:
        text = "# Security Analysis Report\n\n"
        text += f"**Security Score:** {security.get('score', 0)}/100\n\n"
        text += "## Summary\n\n"
        text += f"{security.get('summary', 'No summary available.')}\n\n"

        risks = security.get("risks", [])
        if risks:
            text += "## Risks\n\n"
            for risk in risks[:15]:
                severity = risk.get("severity", "info").upper()
                text += f"### [{severity}] {risk.get('title', 'Untitled')}\n"
                text += f"{risk.get('description', '')}\n\n"
                text += f"> **Recommendation:** {risk.get('recommendation', '')}\n\n"

        text += "## Statistics\n\n"
        text += f"- Open Ports: {security.get('open_ports', 0)}\n"
        text += f"- Public Resources: {security.get('public_resources', 0)}\n"
        text += f"- Weak Security Groups: {security.get('weak_security_groups', 0)}\n"
        text += f"- Unencrypted Storage: {security.get('unencrypted_storage', 0)}\n"
        text += f"- Dangerous Policies: {security.get('dangerous_policies', 0)}\n"

        return text

    @staticmethod
    def generate_summary_report(
        project: Optional[Dict], resources: List, dna: Optional[Dict]
    ) -> str:
        text = "# Infrastructure Summary\n\n"
        if project:
            text += f"**Project:** {project.get('name', 'Unnamed')}\n"
            text += f"**Type:** {project.get('project_type', 'Unknown')}\n"
            text += f"**Architecture:** {project.get('architecture_type', 'N/A')}\n"

        text += f"\n**Total Resources:** {len(resources)}\n\n"

        resource_types = {}
        for r in resources:
            t = r.get("type", "unknown")
            resource_types[t] = resource_types.get(t, 0) + 1

        text += "## Resources by Type\n\n"
        for rtype, count in sorted(resource_types.items(), key=lambda x: -x[1]):
            text += f"- **{rtype}**: {count}\n"

        if dna:
            text += f"\n## Infrastructure Health\n\n"
            text += f"- **Overall DNA Score:** {dna.get('overall', 'N/A')}/100\n"
            text += f"- **Level:** {dna.get('level', 'N/A')}\n"

        return text
