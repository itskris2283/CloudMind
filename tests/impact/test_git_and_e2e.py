import json
import os
import subprocess
import pytest
from app.cli import EXIT_INCOMPLETE, EXIT_OK, EXIT_OPERATIONAL_ERROR, EXIT_POLICY_VIOLATION, main
from app.impact.git_loader import GitLoaderError, GitRevisionLoader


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


def _init_temp_repo(tmp_path) -> str:
    repo = str(tmp_path / "repo")
    os.makedirs(repo, exist_ok=True)
    _git(repo, "init")
    _git(repo, "config", "user.name", "CloudMind Test")
    _git(repo, "config", "user.email", "test@cloudmind.local")
    return repo


def test_git_loader_safety_and_unicode_spaces(tmp_path):
    repo = _init_temp_repo(tmp_path)
    subdir = os.path.join(repo, "infra dir")
    os.makedirs(subdir, exist_ok=True)
    tf_file = os.path.join(subdir, "main config.tf")
    with open(tf_file, "w", encoding="utf-8") as fh:
        fh.write('resource "aws_vpc" "main" {\n  cidr_block = "10.0.0.0/16"\n}\n')
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "initial")

    loader = GitRevisionLoader(repo_path=repo)
    sha = loader.resolve_revision("HEAD")
    loaded = loader.load_snapshot_files(sha, "HEAD", scope_path="infra dir")
    assert "infra dir/main config.tf" in loaded.files

    with pytest.raises(GitLoaderError):
        loader.validate_ref("--upload-pack=evil")
    with pytest.raises(GitLoaderError):
        loader.normalize_scope_path("../outside")
    with pytest.raises(GitLoaderError):
        loader.resolve_revision("nonexistent-ref-xyz")


def test_cli_end_to_end_scenarios_and_exit_codes(tmp_path, capsys):
    repo = _init_temp_repo(tmp_path)
    infra = os.path.join(repo, "infra")
    os.makedirs(infra, exist_ok=True)

    # Commit 1: Secure baseline with VPC -> Subnet -> SG -> Instance + RDS
    base_tf = (
        'resource "aws_vpc" "main" {\n'
        '  cidr_block = "10.0.0.0/16"\n'
        '}\n'
        'resource "aws_subnet" "private" {\n'
        '  vpc_id     = aws_vpc.main.id\n'
        '  cidr_block = "10.0.1.0/24"\n'
        '}\n'
        'resource "aws_security_group" "db" {\n'
        '  name   = "db-sg"\n'
        '  vpc_id = aws_vpc.main.id\n'
        '  ingress {\n'
        '    from_port   = 5432\n'
        '    to_port     = 5432\n'
        '    protocol    = "tcp"\n'
        '    cidr_blocks = ["10.0.0.0/16"]\n'
        '  }\n'
        '}\n'
        'resource "aws_db_instance" "primary" {\n'
        '  identifier             = "primary-db"\n'
        '  storage_encrypted      = true\n'
        '  vpc_security_group_ids = [aws_security_group.db.id]\n'
        '}\n'
    )
    with open(os.path.join(infra, "main.tf"), "w", encoding="utf-8") as fh:
        fh.write(base_tf)
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "base infra")
    base_sha = _git(repo, "rev-parse", "HEAD")

    # Commit 2 (branch): Open DB SG to 0.0.0.0/0 -> triggers security regression & blast radius
    _git(repo, "checkout", "-b", "pr-open-db")
    head_tf = base_tf.replace('cidr_blocks = ["10.0.0.0/16"]', 'cidr_blocks = ["0.0.0.0/0"]')
    with open(os.path.join(infra, "main.tf"), "w", encoding="utf-8") as fh:
        fh.write(head_tf)
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "open db ingress")

    # 1. JSON output + fail-on high -> exit 1
    out_json = str(tmp_path / "report.json")
    rc = main(
        [
            "impact",
            "--repo",
            repo,
            "--base",
            base_sha,
            "--head",
            "HEAD",
            "--path",
            "infra",
            "--merge-base",
            "--format",
            "json",
            "--output",
            out_json,
            "--fail-on",
            "high",
        ]
    )
    assert rc == EXIT_POLICY_VIOLATION
    with open(out_json, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    assert data["summary"]["modified_resources"] == 1
    assert data["summary"]["introduced_security_findings"] == 1
    assert data["summary"]["potentially_affected_resources"] == 1
    assert data["dependency_impacts"][0]["direct_consumers"][0]["identity"] == "dir:infra::aws_db_instance.primary"

    # 2. Markdown output to stdout without fail-on -> exit 0
    rc_md = main(
        [
            "impact",
            "--repo",
            repo,
            "--base",
            base_sha,
            "--head",
            "HEAD",
            "--path",
            "infra",
            "--format",
            "markdown",
        ]
    )
    assert rc_md == EXIT_OK
    captured = capsys.readouterr()
    assert "# CloudMind Impact Report" in captured.out
    assert "TF_AWS_SG_UNRESTRICTED_INGRESS" in captured.out

    # 3. Invalid revision -> exit 2 and error on stderr
    rc_err = main(["impact", "--repo", repo, "--base", "does-not-exist", "--head", "HEAD"])
    assert rc_err == EXIT_OPERATIONAL_ERROR
    err_cap = capsys.readouterr()
    assert "Error:" in err_cap.err

    # 4. Incomplete analysis (broken HCL) -> exit 3
    with open(os.path.join(infra, "broken.tf"), "w", encoding="utf-8") as fh:
        fh.write('resource "aws_vpc" "broken" { cidr_block = ')
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "broken hcl")
    rc_inc = main(["impact", "--repo", repo, "--base", base_sha, "--head", "HEAD", "--path", "infra", "--format", "json"])
    assert rc_inc == EXIT_INCOMPLETE
