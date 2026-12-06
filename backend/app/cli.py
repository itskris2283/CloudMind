import argparse
import asyncio
import sys
from typing import List, Optional
from app.impact.analyzer import ImpactAnalyzer
from app.impact.formatters import format_json, format_markdown
from app.impact.git_loader import GitLoaderError
from app.impact.models import AnalysisStatus

EXIT_OK = 0
EXIT_POLICY_VIOLATION = 1
EXIT_OPERATIONAL_ERROR = 2
EXIT_INCOMPLETE = 3


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cloudmind",
        description="CloudMind Developer CLI — Infrastructure-aware PR impact and blast radius analysis.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    impact_parser = subparsers.add_parser(
        "impact",
        help="Compare Terraform infrastructure across two Git revisions.",
    )
    impact_parser.add_argument(
        "--base",
        required=True,
        help="Base Git revision (commit SHA, branch, or tag).",
    )
    impact_parser.add_argument(
        "--head",
        default="HEAD",
        help="Head Git revision to compare against base (default: HEAD).",
    )
    impact_parser.add_argument(
        "--repo",
        default=".",
        help="Path to the Git repository (default: current directory).",
    )
    impact_parser.add_argument(
        "--path",
        default=None,
        help="Optional repository-relative directory scope (e.g. infrastructure/).",
    )
    impact_parser.add_argument(
        "--merge-base",
        action="store_true",
        help="Compare merge-base(base, head) against head (recommended for pull requests).",
    )
    impact_parser.add_argument(
        "--format",
        choices=["markdown", "json"],
        default="markdown",
        help="Output format (default: markdown).",
    )
    impact_parser.add_argument(
        "--output",
        default=None,
        help="Optional file path to write the rendered report.",
    )
    impact_parser.add_argument(
        "--fail-on",
        choices=["critical", "high", "medium", "low"],
        default=None,
        help="Exit with code 1 if an introduced or updated security finding meets or exceeds this severity.",
    )
    return parser


async def _run_impact(args: argparse.Namespace) -> int:
    analyzer = ImpactAnalyzer()
    try:
        report = await analyzer.analyze_git_revisions(
            repo_path=args.repo,
            base_ref=args.base,
            head_ref=args.head,
            scope_path=args.path,
            merge_base=args.merge_base,
        )
    except (GitLoaderError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return EXIT_OPERATIONAL_ERROR

    rendered = (
        format_json(report)
        if args.format == "json"
        else format_markdown(report)
    )

    if args.output:
        try:
            with open(args.output, "w", encoding="utf-8") as fh:
                fh.write(rendered)
                if not rendered.endswith("\n"):
                    fh.write("\n")
        except OSError as exc:
            print(f"Error writing output file {args.output}: {exc}", file=sys.stderr)
            return EXIT_OPERATIONAL_ERROR
    else:
        print(rendered)

    if analyzer.exceeds_threshold(report, args.fail_on):
        return EXIT_POLICY_VIOLATION

    if report.analysis.get("status") == AnalysisStatus.INCOMPLETE.value:
        return EXIT_INCOMPLETE

    return EXIT_OK


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else EXIT_OPERATIONAL_ERROR

    if args.command == "impact":
        return asyncio.run(_run_impact(args))

    return EXIT_OPERATIONAL_ERROR


if __name__ == "__main__":
    sys.exit(main())
