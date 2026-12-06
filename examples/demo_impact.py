"""Reproducible CloudMind Impact demonstration in an isolated temporary Git repository."""

import os
import subprocess
import sys
import tempfile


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


BASE_TF = """resource "aws_vpc" "main" {
  cidr_block = "10.0.0.0/16"
}

resource "aws_subnet" "public" {
  vpc_id     = aws_vpc.main.id
  cidr_block = "10.0.1.0/24"
}

resource "aws_subnet" "private" {
  vpc_id     = aws_vpc.main.id
  cidr_block = "10.0.2.0/24"
}

resource "aws_security_group" "database" {
  name   = "database-sg"
  vpc_id = aws_vpc.main.id

  ingress {
    from_port   = 5432
    to_port     = 5432
    protocol    = "tcp"
    cidr_blocks = ["10.0.0.0/16"]
  }
}

resource "aws_instance" "application" {
  ami                    = "ami-0c55b159cbfafe1f0"
  instance_type          = "t3.medium"
  subnet_id              = aws_subnet.public.id
  vpc_security_group_ids = [aws_security_group.database.id]
}

resource "aws_db_instance" "primary" {
  identifier             = "primary-postgres"
  engine                 = "postgres"
  instance_class         = "db.t3.medium"
  storage_encrypted      = true
  vpc_security_group_ids = [aws_security_group.database.id]
}
"""


def main() -> int:
    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    backend_dir = os.path.join(repo_root, "backend")

    with tempfile.TemporaryDirectory(prefix="cloudmind-impact-demo-") as tmp_dir:
        _git(tmp_dir, "init")
        _git(tmp_dir, "config", "user.name", "Demo Engineer")
        _git(tmp_dir, "config", "user.email", "demo@cloudmind.local")

        infra_dir = os.path.join(tmp_dir, "infrastructure")
        os.makedirs(infra_dir, exist_ok=True)
        tf_path = os.path.join(infra_dir, "main.tf")

        with open(tf_path, "w", encoding="utf-8") as fh:
            fh.write(BASE_TF)
        _git(tmp_dir, "add", ".")
        _git(tmp_dir, "commit", "-m", "chore: baseline secure AWS infrastructure")
        base_sha = _git(tmp_dir, "rev-parse", "HEAD")

        _git(tmp_dir, "checkout", "-b", "pr/open-db-sg")
        updated_tf = BASE_TF.replace(
            'cidr_block = "10.0.0.0/16"',
            'cidr_block           = "10.0.0.0/16"\n  enable_dns_hostnames = true',
        ).replace(
            'cidr_blocks = ["10.0.0.0/16"]',
            'cidr_blocks = ["0.0.0.0/0"]',
        )
        with open(tf_path, "w", encoding="utf-8") as fh:
            fh.write(updated_tf)
        _git(tmp_dir, "add", ".")
        _git(tmp_dir, "commit", "-m", "feat: enable VPC DNS hostnames and open database SG")

        env = os.environ.copy()
        env["PYTHONPATH"] = backend_dir

        proc = subprocess.run(
            [
                sys.executable,
                "-m",
                "app.cli",
                "impact",
                "--repo",
                tmp_dir,
                "--base",
                base_sha,
                "--head",
                "HEAD",
                "--path",
                "infrastructure",
                "--merge-base",
                "--format",
                "markdown",
                "--fail-on",
                "high",
            ],
            env=env,
            text=True,
            encoding="utf-8",
        )
        print(f"\n[CloudMind Impact CLI exited with code {proc.returncode}]")
        return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
