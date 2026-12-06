import pytest
from app.impact.analyzer import ImpactAnalyzer


@pytest.mark.asyncio
async def test_formatting_and_comment_changes_produce_no_semantic_diff():
    base_files = {
        "main.tf": (
            'resource "aws_vpc" "main" {\n'
            '  cidr_block = "10.0.0.0/16"\n'
            '  tags = { Name = "main", Env = "prod" }\n'
            "}\n"
        )
    }
    head_files = {
        "main.tf": (
            "# Added comment\n"
            'resource "aws_vpc" "main" {\n'
            '  tags = { Env = "prod", Name = "main" }\n'
            '  cidr_block   =   "10.0.0.0/16"\n'
            "}\n"
        )
    }
    report = await ImpactAnalyzer().analyze_file_maps(base_files, head_files)
    assert report.resource_changes == []
    assert report.relationship_changes == []
    assert report.security_regressions == []


@pytest.mark.asyncio
async def test_relocation_across_files_not_false_add_remove():
    base_files = {
        "main.tf": 'resource "aws_vpc" "main" {\n  cidr_block = "10.0.0.0/16"\n}\n',
    }
    head_files = {
        "network.tf": 'resource "aws_vpc" "main" {\n  cidr_block = "10.0.0.0/16"\n}\n',
    }
    report = await ImpactAnalyzer().analyze_file_maps(base_files, head_files)
    assert len(report.resource_changes) == 1
    rc = report.resource_changes[0]
    assert rc.change_type == "relocated"
    assert rc.previous_file == "main.tf"
    assert rc.current_file == "network.tf"
    assert report.summary["added_resources"] == 0
    assert report.summary["removed_resources"] == 0


@pytest.mark.asyncio
async def test_11th_ingress_rule_and_secret_redaction():
    def make_sg(cidr11: str, pw: str) -> str:
        rules = "\n".join(
            f'  ingress {{\n    from_port = {9000 + i}\n    to_port = {9000 + i}\n    protocol = "tcp"\n    cidr_blocks = ["{cidr11 if i == 10 else "10.0.0.0/8"}"]\n  }}'
            for i in range(11)
        )
        return (
            f'resource "aws_security_group" "app" {{\n{rules}\n}}\n'
            f'resource "aws_db_instance" "db" {{\n  engine = "postgres"\n  password = "{pw}"\n  storage_encrypted = true\n}}\n'
        )

    report = await ImpactAnalyzer().analyze_file_maps(
        {"main.tf": make_sg("10.0.0.0/8", "old-secret-pw-123")},
        {"main.tf": make_sg("0.0.0.0/0", "new-secret-pw-456")},
    )
    by_id = {rc.identity: rc for rc in report.resource_changes}
    sg_change = by_id["root::aws_security_group.app"]
    assert any(ac.path == "ingress[10].cidr_blocks[0]" and ac.current == "0.0.0.0/0" for ac in sg_change.attribute_changes)

    db_change = by_id["root::aws_db_instance.db"]
    pw_change = next(ac for ac in db_change.attribute_changes if ac.path == "password")
    assert pw_change.redacted is True
    assert pw_change.previous == "[REDACTED]"
    assert pw_change.current == "[REDACTED]"
    assert "old-secret-pw-123" not in str(report.to_dict())
    assert "new-secret-pw-456" not in str(report.to_dict())
