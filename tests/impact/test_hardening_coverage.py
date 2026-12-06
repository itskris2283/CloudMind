import os
import subprocess
import sys
import pytest
from app.cli import EXIT_POLICY_VIOLATION, main
from app.impact.analyzer import ImpactAnalyzer
from app.impact.formatters import format_json, format_markdown
from app.parser.terraform.terraform_parser import TerraformParser
from app.security.analyzer import SecurityAnalyzer


def _git(repo: str, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", repo, *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=True,
        text=True,
        encoding="utf-8",
    )
    return proc.stdout.strip()


@pytest.mark.asyncio
async def test_examples_main_tf_security_score_and_findings():
    tf_path = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "..", "examples", "main.tf")
    )
    with open(tf_path, "r", encoding="utf-8") as fh:
        content = fh.read()

    parsed = await TerraformParser().parse({"main.tf": content})
    sec = SecurityAnalyzer().analyze_full(parsed.resources, parsed.relationships)

    # 100 - 5 (db public) - 3 (db unencrypted) - 5 (ec2 public) - 7 (sg:22) - 2 (sg:80) - 2 (sg:443) = 76
    assert sec["score"] == 76
    assert sec["total_risks"] == 6
    rule_ids = [r["rule_id"] for r in sec["risks"]]
    assert rule_ids.count("TF_AWS_SG_UNRESTRICTED_INGRESS") == 3
    assert rule_ids.count("TF_AWS_PUBLIC_EXPOSURE") == 2
    assert rule_ids.count("TF_AWS_RDS_ENCRYPTION_DISABLED") == 1
    # Ensure no duplicate finding_ids
    fids = [r["finding_id"] for r in sec["risks"]]
    assert len(fids) == len(set(fids))


@pytest.mark.asyncio
async def test_ingress_rule_reordering_produces_no_false_regression():
    rule_a = '  ingress {\n    from_port = 80\n    to_port = 80\n    protocol = "tcp"\n    cidr_blocks = ["0.0.0.0/0"]\n  }'
    rule_b = '  ingress {\n    from_port = 22\n    to_port = 22\n    protocol = "tcp"\n    cidr_blocks = ["0.0.0.0/0"]\n  }'
    base_tf = f'resource "aws_security_group" "web" {{\n{rule_a}\n{rule_b}\n}}\n'
    head_tf = f'resource "aws_security_group" "web" {{\n{rule_b}\n{rule_a}\n}}\n'

    report = await ImpactAnalyzer().analyze_file_maps({"main.tf": base_tf}, {"main.tf": head_tf})
    assert report.security_regressions == []


@pytest.mark.asyncio
async def test_iam_statement_reordering_without_sid_produces_no_false_regression():
    stmt_read = '{"Effect":"Allow","Action":"s3:GetObject","Resource":"*"}'
    stmt_wild = '{"Effect":"Allow","Action":"*","Resource":"*"}'
    base_tf = (
        'resource "aws_iam_policy" "p" {\n'
        '  name = "p"\n'
        f'  policy = "{{\\"Version\\":\\"2012-10-17\\",\\"Statement\\":[{stmt_read},{stmt_wild}]}}"\n'
        '}\n'
    )
    # Escape quotes for HCL string
    base_tf = (
        'resource "aws_iam_policy" "p" {\n'
        '  name = "p"\n'
        '  policy = "{\\"Version\\":\\"2012-10-17\\",\\"Statement\\":[{\\"Effect\\":\\"Allow\\",\\"Action\\":\\"s3:GetObject\\",\\"Resource\\":\\"*\\"},{\\"Effect\\":\\"Allow\\",\\"Action\\":\\"*\\",\\"Resource\\":\\"*\\"}]}"\n'
        '}\n'
    )
    head_tf = (
        'resource "aws_iam_policy" "p" {\n'
        '  name = "p"\n'
        '  policy = "{\\"Version\\":\\"2012-10-17\\",\\"Statement\\":[{\\"Effect\\":\\"Allow\\",\\"Action\\":\\"*\\",\\"Resource\\":\\"*\\"},{\\"Effect\\":\\"Allow\\",\\"Action\\":\\"s3:GetObject\\",\\"Resource\\":\\"*\\"}]}"\n'
        '}\n'
    )
    report = await ImpactAnalyzer().analyze_file_maps({"main.tf": base_tf}, {"main.tf": head_tf})
    assert report.security_regressions == []


@pytest.mark.asyncio
async def test_indeterminate_security_expressions_not_marked_resolved():
    base_tf = (
        'resource "aws_security_group" "db" {\n'
        '  ingress {\n'
        '    from_port = 5432\n'
        '    to_port = 5432\n'
        '    protocol = "tcp"\n'
        '    cidr_blocks = ["0.0.0.0/0"]\n'
        '  }\n'
        '}\n'
        'resource "aws_db_instance" "main" {\n'
        '  storage_encrypted = false\n'
        '}\n'
    )
    head_tf = (
        'resource "aws_security_group" "db" {\n'
        '  ingress {\n'
        '    from_port = 5432\n'
        '    to_port = 5432\n'
        '    protocol = "tcp"\n'
        '    cidr_blocks = var.allowed_cidrs\n'
        '  }\n'
        '}\n'
        'resource "aws_db_instance" "main" {\n'
        '  storage_encrypted = var.enable_encryption\n'
        '}\n'
    )
    report = await ImpactAnalyzer().analyze_file_maps({"main.tf": base_tf}, {"main.tf": head_tf})
    statuses = {r.rule_id: r.status for r in report.security_regressions}
    assert statuses["TF_AWS_SG_UNRESTRICTED_INGRESS"] == "indeterminate"
    assert statuses["TF_AWS_RDS_ENCRYPTION_DISABLED"] == "indeterminate"
    assert report.summary["resolved_security_findings"] == 0
    assert report.summary["indeterminate_security_checks"] >= 2


@pytest.mark.asyncio
async def test_heredoc_and_scope_isolation():
    files = {
        "envs/dev/main.tf": (
            'resource "aws_instance" "scripted" {\n'
            '  user_data = <<-EOF\n'
            '    resource "aws_vpc" "fake_in_heredoc" {\n'
            '      cidr_block = "1.2.3.4/32"\n'
            '    }\n'
            '  EOF\n'
            '}\n'
            'resource "aws_vpc" "main" {\n'
            '  cidr_block = "10.0.0.0/16"\n'
            '}\n'
        ),
        "envs/prod/main.tf": (
            'resource "aws_vpc" "main" {\n'
            '  cidr_block = "10.1.0.0/16"\n'
            '}\n'
            'resource "aws_subnet" "prod_sub" {\n'
            '  vpc_id = aws_vpc.main.id\n'
            '}\n'
        ),
    }
    report = await ImpactAnalyzer().analyze_file_maps({}, files)
    added_ids = {r.identity for r in report.resource_changes}
    assert "dir:envs/dev::aws_vpc.main" in added_ids
    assert "dir:envs/prod::aws_vpc.main" in added_ids
    assert "dir:envs/dev::aws_instance.scripted" in added_ids
    # Heredoc fake resource must not be indexed
    assert not any("fake_in_heredoc" in rid for rid in added_ids)
    # Prod vpc line should be 1, dev vpc line should be 8
    by_id = {r.identity: r for r in report.resource_changes}
    assert by_id["dir:envs/prod::aws_vpc.main"].current_line == 1
    assert by_id["dir:envs/dev::aws_vpc.main"].current_line == 8


@pytest.mark.asyncio
async def test_connection_string_redaction_markdown_escape_and_determinism():
    base_tf = (
        'resource "aws_instance" "app" {\n'
        '  description = "https://example.com [click](https://evil.test) @admin"\n'
        '  user_data   = "postgres://admin:supersecret99@db.internal:5432/prod"\n'
        '}\n'
    )
    head_tf = (
        'resource "aws_instance" "app" {\n'
        '  description = "https://example.com [click](https://evil2.test) @admin"\n'
        '  user_data   = "postgres://admin:newsecret88@db.internal:5432/prod"\n'
        '}\n'
    )
    r1 = await ImpactAnalyzer().analyze_file_maps({"main.tf": base_tf}, {"main.tf": head_tf})
    r2 = await ImpactAnalyzer().analyze_file_maps({"main.tf": base_tf}, {"main.tf": head_tf})
    assert format_json(r1) == format_json(r2)

    md = format_markdown(r1)
    assert "supersecret99" not in md
    assert "newsecret88" not in md
    assert "supersecret99" not in format_json(r1)
    # Attribute values are rendered inside inline backtick code spans (neutralizing links/mentions)
    assert "`https://example.com [click](https://evil.test) @admin`" in md
    # Prose escaping neutralizes links, mentions, and HTML
    from app.impact.formatters import _md_escape
    escaped_prose = _md_escape("[click](https://evil.test) @admin <script>")
    assert "\\[click\\]" in escaped_prose
    assert "\\@admin" in escaped_prose
    assert "&lt;script&gt;" in escaped_prose


def test_working_tree_preserved_and_exit_precedence(tmp_path):
    repo = str(tmp_path / "repo")
    os.makedirs(repo, exist_ok=True)
    _git(repo, "init")
    _git(repo, "config", "user.name", "Test")
    _git(repo, "config", "user.email", "test@local")

    with open(os.path.join(repo, "main.tf"), "w", encoding="utf-8") as fh:
        fh.write(
            'resource "aws_security_group" "db" {\n'
            '  ingress {\n'
            '    from_port = 5432\n'
            '    to_port = 5432\n'
            '    protocol = "tcp"\n'
            '    cidr_blocks = ["10.0.0.0/16"]\n'
            '  }\n'
            '}\n'
        )
    _git(repo, "add", "main.tf")
    _git(repo, "commit", "-m", "base")
    base_sha = _git(repo, "rev-parse", "HEAD")

    with open(os.path.join(repo, "main.tf"), "w", encoding="utf-8") as fh:
        fh.write(
            'resource "aws_security_group" "db" {\n'
            '  ingress {\n'
            '    from_port = 5432\n'
            '    to_port = 5432\n'
            '    protocol = "tcp"\n'
            '    cidr_blocks = ["0.0.0.0/0"]\n'
            '  }\n'
            '}\n'
        )
    with open(os.path.join(repo, "broken.tf"), "w", encoding="utf-8") as fh:
        fh.write('resource "aws_vpc" "bad" { cidr = ')
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "head with regression and broken file")

    # Add staged, unstaged, and untracked changes to verify read-only preservation
    with open(os.path.join(repo, "main.tf"), "a", encoding="utf-8") as fh:
        fh.write("# unstaged comment\n")
    with open(os.path.join(repo, "untracked.tf"), "w", encoding="utf-8") as fh:
        fh.write("# untracked\n")

    rc = main(["impact", "--repo", repo, "--base", base_sha, "--head", "HEAD", "--fail-on", "high", "--format", "json"])
    # Confirmed critical regression takes precedence over incomplete status
    assert rc == EXIT_POLICY_VIOLATION

    status_after = _git(repo, "status", "--short")
    assert "M main.tf" in status_after
    assert "?? untracked.tf" in status_after


def test_offline_imports_no_db_or_ml():
    for mod in ("motor", "pymongo", "chromadb", "sentence_transformers", "fastapi"):
        assert mod not in sys.modules
