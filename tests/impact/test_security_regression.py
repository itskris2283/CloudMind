import pytest
from app.impact.analyzer import ImpactAnalyzer


@pytest.mark.asyncio
async def test_security_regression_lifecycle_and_line_movement():
    base_tf = (
        'resource "aws_security_group" "db" {\n'
        '  name = "db-sg"\n'
        '  ingress {\n'
        '    from_port   = 5432\n'
        '    to_port     = 5432\n'
        '    protocol    = "tcp"\n'
        '    cidr_blocks = ["10.0.0.0/16"]\n'
        '  }\n'
        '}\n'
        'resource "aws_db_instance" "main" {\n'
        '  identifier        = "db"\n'
        '  storage_encrypted = false\n'
        '}\n'
        'resource "aws_security_group" "web_https" {\n'
        '  name = "web-https"\n'
        '  ingress {\n'
        '    from_port   = 443\n'
        '    to_port     = 443\n'
        '    protocol    = "tcp"\n'
        '    cidr_blocks = ["0.0.0.0/0"]\n'
        '  }\n'
        '}\n'
    )
    head_tf = (
        '# Comments shift lines down\n'
        '# Line 2\n'
        'resource "aws_security_group" "web_https" {\n'
        '  name = "web-https"\n'
        '  ingress {\n'
        '    from_port   = 443\n'
        '    to_port     = 443\n'
        '    protocol    = "tcp"\n'
        '    cidr_blocks = ["0.0.0.0/0"]\n'
        '  }\n'
        '}\n'
        'resource "aws_security_group" "db" {\n'
        '  name = "db-sg"\n'
        '  ingress {\n'
        '    from_port   = 5432\n'
        '    to_port     = 5432\n'
        '    protocol    = "tcp"\n'
        '    cidr_blocks = ["0.0.0.0/0"]\n'
        '  }\n'
        '}\n'
        'resource "aws_db_instance" "main" {\n'
        '  identifier        = "db"\n'
        '  storage_encrypted = true\n'
        '}\n'
    )

    report = await ImpactAnalyzer().analyze_file_maps({"main.tf": base_tf}, {"main.tf": head_tf})

    # web_https moved lines but did not change -> NOT in regressions!
    ids = {r.resource_identity: r for r in report.security_regressions}
    assert "root::aws_security_group.web_https" not in ids

    db_sg = ids["root::aws_security_group.db"]
    assert db_sg.status == "introduced"
    assert db_sg.severity == "critical"
    assert db_sg.rule_id == "TF_AWS_SG_UNRESTRICTED_INGRESS"

    db_enc = ids["root::aws_db_instance.main"]
    assert db_enc.status == "resolved"
    assert db_enc.rule_id == "TF_AWS_RDS_ENCRYPTION_DISABLED"


@pytest.mark.asyncio
async def test_more_than_20_findings_not_truncated():
    def make_dbs(count: int, encrypted: bool) -> str:
        return "\n".join(
            f'resource "aws_db_instance" "db_{i}" {{\n  identifier = "db-{i}"\n  storage_encrypted = {str(encrypted).lower()}\n}}'
            for i in range(count)
        )

    report = await ImpactAnalyzer().analyze_file_maps(
        {"main.tf": make_dbs(25, True)},
        {"main.tf": make_dbs(25, False)},
    )
    assert report.summary["introduced_security_findings"] == 25
    assert len([r for r in report.security_regressions if r.status == "introduced"]) == 25


@pytest.mark.asyncio
async def test_ipv6_and_iam_wildcard_detection():
    base_tf = (
        'resource "aws_security_group" "v6" {\n'
        '  name = "v6"\n'
        '  ingress {\n'
        '    from_port        = 22\n'
        '    to_port          = 22\n'
        '    protocol         = "tcp"\n'
        '    ipv6_cidr_blocks = ["::/0"]\n'
        '  }\n'
        '}\n'
        'resource "aws_iam_policy" "admin" {\n'
        '  name   = "admin"\n'
        '  policy = "{\\"Version\\":\\"2012-10-17\\",\\"Statement\\":[{\\"Effect\\":\\"Allow\\",\\"Action\\":\\"*\\",\\"Resource\\":\\"*\\"}]}"\n'
        '}\n'
    )
    report = await ImpactAnalyzer().analyze_file_maps({}, {"main.tf": base_tf})
    rules = {r.rule_id: r for r in report.security_regressions}
    assert "TF_AWS_SG_UNRESTRICTED_INGRESS" in rules
    assert rules["TF_AWS_SG_UNRESTRICTED_INGRESS"].severity == "critical"
    assert "TF_AWS_IAM_WILDCARD_ALLOW" in rules
    assert rules["TF_AWS_IAM_WILDCARD_ALLOW"].severity == "high"
