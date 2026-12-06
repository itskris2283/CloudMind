# CloudMind Impact — Infrastructure-Aware PR Change Impact & Blast Radius Analyzer

## Overview

**CloudMind Impact** compares Terraform configurations across two Git revisions (`base` vs `head` or `merge-base` vs `head`), identifies semantic resource and attribute changes, calculates downstream consumer blast radius, detects newly introduced or resolved security findings, and produces deterministic JSON and Markdown reports.

Unlike CloudMind's web-based single-snapshot pipeline, **CloudMind Impact runs completely offline** in memory—no MongoDB, ChromaDB, Redis, SentenceTransformers, OpenRouter API keys, or running FastAPI server are required.

## Installation & Minimal Dependencies

CloudMind Impact requires Python 3.10+ and only the core static-analysis packages:

```bash
pip install python-hcl2==4.3.4 networkx==3.3
```

(These are already included in `backend/requirements.txt`.)

## CLI Usage

Run via Python module from the repository root (with `PYTHONPATH=backend`):

```bash
# Compare two commits or branches (Markdown report to stdout)
PYTHONPATH=backend python -m app.cli impact --base master --head HEAD

# PR-style merge-base comparison scoped to a directory, failing CI on high+ regressions
PYTHONPATH=backend python -m app.cli impact \
  --base origin/master \
  --head HEAD \
  --merge-base \
  --path infrastructure/ \
  --fail-on high

# Machine-readable JSON output written to a file
PYTHONPATH=backend python -m app.cli impact \
  --base HEAD~1 \
  --head HEAD \
  --format json \
  --output impact-report.json
```

### Exit Code Contract

| Code | Meaning |
|---:|---|
| `0` | Analysis completed (`complete` or `complete_with_limitations`) and no `--fail-on` regression threshold was violated. |
| `1` | An **introduced** or **updated** security finding met or exceeded the `--fail-on` severity threshold (evaluated before `3` so confirmed regressions are never masked). |
| `2` | Invalid CLI arguments, invalid/missing Git revision, path traversal, or operational error. |
| `3` | Analysis incomplete (e.g., HCL syntax error, duplicate resource identity, fallback regex parse, or snapshot limit exceeded) with no `--fail-on` policy violation. |

## Architecture & Algorithms

1. **Safe Git Revision Loader (`backend/app/impact/git_loader.py`):**
   - Validates revision refs and repo-relative `--path` scopes against option injection and path traversal.
   - Invokes `git` with argument arrays (`shell=False`), lists `.tf`/`.tfvars` blobs via `git ls-tree -r -z`, and batch-reads objects via a single `git cat-file --batch` subprocess without touching the working tree.
2. **Infrastructure Snapshot Builder (`backend/app/impact/snapshot.py`):**
   - Groups files by directory (Terraform configuration scope), parses each file individually with `TerraformParser` (preserving `file`, `line`, and untruncated properties), assigns stable identities (`<scope>::<type>.<name>`), and runs untruncated `SecurityAnalyzer.analyze_full`.
3. **Semantic Diff Engine (`backend/app/impact/semantic_diff.py`):**
   - Compares resources by stable identity (preventing false add/remove when a resource moves between files in the same scope), canonicalizes mapping key order, and diffs nested attributes with best-effort secret redaction (`backend/app/impact/redaction.py`).
4. **Blast Radius Engine (`backend/app/impact/dependency_impact.py` & `backend/app/graph/knowledge_graph.py`):**
   - Uses cycle-safe **Breadth-First Search (BFS)** over **incoming** `references` / `depends_on` edges (`in_edges`) to find direct (depth 1) and indirect (depth >= 2) downstream consumers with deterministic shortest paths.
   - Evaluates removed resources against the **base** graph, added resources against the **head** graph, and modified resources against both.
   - Time complexity per origin: $O(V + E)$ for BFS; $O(|M| \cdot (V + E))$ across $|M|$ changed resources.
5. **Security Regression Engine (`backend/app/impact/security_diff.py`):**
   - Matches findings across snapshots by deterministic `finding_id` (`<rule_id>::<resource_identity>::<discriminator>`), classifying `introduced`, `resolved`, and `updated` findings without false positives from line-number shifts.

## Analysis Semantics & Limitations

- **Static configuration analysis, not `terraform plan`:** Results reflect parsed `.tf`/`.tfvars` structure and do not execute Terraform providers or access live cloud state.
- **Potential impact, not guaranteed failure:** A downstream dependency edge indicates structural coupling, not certainty of outage or resource replacement.
- **Unsupported Terraform constructs:** External/nested `module` block expansion, `count`/`for_each`/`dynamic` runtime expansion, and `moved` blocks are not evaluated. `.tfvars` files are tracked for diagnostics, but their values are not substituted into `.tf` expressions.
- **Indeterminate security checks:** Unresolved `var.*`/`local.*`/`data.*`/`module.*` expressions in security-sensitive attributes (such as `cidr_blocks` or `storage_encrypted`) are classified as `indeterminate` rather than falsely marked secure or resolved.
- **Security rules:** Covers structured AWS Security Group ingress (`0.0.0.0/0`, `::/0` with port-aware severity), public exposure flags, RDS/EBS/S3 encryption checks, and IAM wildcard `Allow` policies. Secret redaction is best-effort.
- **Source provenance:** Line numbers identify the start of the `resource "<type>" "<name>"` block (or `unavailable` if ambiguous); property-level evidence is identified by attribute path.

## Reproducible Demo & Testing

Run the standalone reproducible demo (creates an isolated temporary Git repository):

```bash
PYTHONPATH=backend python examples/demo_impact.py
```

Run the CloudMind Impact test suite:

```bash
PYTHONPATH=backend python -m pytest tests/impact -v
```
