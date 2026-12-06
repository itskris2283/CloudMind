import os
import posixpath
import re
import subprocess
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
from app.impact.models import Diagnostic


class GitLoaderError(RuntimeError):
    """Raised on invalid Git inputs, missing git binary, or git command failure."""


_SAFE_REF_RE = re.compile(r"^[A-Za-z0-9._/\-~^@{}]+$")
_TERRAFORM_EXTENSIONS = (".tf", ".tfvars")


@dataclass
class GitLoadResult:
    revision_sha: str
    revision_ref: str
    files: Dict[str, str]
    diagnostics: List[Diagnostic]
    incomplete: bool = False


class GitRevisionLoader:
    """Safe, read-only Git snapshot extractor using argument arrays (shell=False)."""

    def __init__(
        self,
        repo_path: str = ".",
        timeout_seconds: int = 30,
        max_files: int = 500,
        max_file_bytes: int = 1_000_000,
        max_total_bytes: int = 10_000_000,
    ):
        self.repo_path = os.path.abspath(repo_path)
        self.timeout_seconds = timeout_seconds
        self.max_files = max_files
        self.max_file_bytes = max_file_bytes
        self.max_total_bytes = max_total_bytes

    def validate_ref(self, ref: str) -> str:
        if not ref or not isinstance(ref, str):
            raise GitLoaderError("Git revision reference must be a non-empty string")
        ref = ref.strip()
        if ref.startswith("-"):
            raise GitLoaderError(f"Invalid Git revision reference (option-like): {ref!r}")
        if any(ord(c) < 32 for c in ref) or ".." in ref and not re.match(r"^[A-Za-z0-9._/\-~^@{}]+$", ref):
            raise GitLoaderError(f"Invalid characters in Git revision reference: {ref!r}")
        if not _SAFE_REF_RE.match(ref):
            raise GitLoaderError(f"Unsupported characters in Git revision reference: {ref!r}")
        return ref

    def normalize_scope_path(self, scope_path: Optional[str]) -> Optional[str]:
        if scope_path is None or not scope_path.strip():
            return None
        raw = scope_path.strip().replace("\\", "/")
        if raw.startswith("-") or raw.startswith("/") or os.path.isabs(scope_path):
            raise GitLoaderError(f"Scope path must be repository-relative: {scope_path!r}")
        norm = posixpath.normpath(raw)
        if norm == ".":
            return None
        if norm == ".." or norm.startswith("../"):
            raise GitLoaderError(f"Scope path escapes repository root: {scope_path!r}")
        return norm.rstrip("/")

    def _run_git(self, args: List[str], input_bytes: Optional[bytes] = None) -> bytes:
        cmd = ["git", "-C", self.repo_path, *args]
        try:
            proc = subprocess.run(
                cmd,
                input=input_bytes,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=self.timeout_seconds,
                shell=False,
                check=False,
            )
        except FileNotFoundError as exc:
            raise GitLoaderError("Git executable not found on PATH") from exc
        except subprocess.TimeoutExpired as exc:
            raise GitLoaderError(f"Git command timed out after {self.timeout_seconds}s: {' '.join(args)}") from exc

        if proc.returncode != 0:
            err = proc.stderr.decode("utf-8", errors="replace").strip()
            raise GitLoaderError(f"Git command failed ({' '.join(args)}): {err}")
        return proc.stdout

    def ensure_git_repo(self) -> None:
        if not os.path.isdir(self.repo_path):
            raise GitLoaderError(f"Repository path does not exist: {self.repo_path}")
        out = self._run_git(["rev-parse", "--is-inside-work-tree"]).decode("utf-8", errors="replace").strip()
        if out != "true":
            raise GitLoaderError(f"Path is not a Git working tree: {self.repo_path}")

    def resolve_revision(self, ref: str) -> str:
        safe_ref = self.validate_ref(ref)
        out = self._run_git(["rev-parse", "--verify", f"{safe_ref}^{{commit}}"])
        return out.decode("utf-8", errors="replace").strip()

    def resolve_merge_base(self, base_ref: str, head_ref: str) -> Tuple[str, str]:
        base_sha = self.resolve_revision(base_ref)
        head_sha = self.resolve_revision(head_ref)
        try:
            mb = self._run_git(["merge-base", base_sha, head_sha]).decode("utf-8", errors="replace").strip()
        except GitLoaderError as exc:
            raise GitLoaderError(
                f"Unable to determine merge-base between {base_ref} ({base_sha[:8]}) and {head_ref} ({head_sha[:8]}). "
                "The repository may be shallow or have unrelated histories."
            ) from exc
        if not mb:
            raise GitLoaderError(f"Empty merge-base between {base_ref} and {head_ref}")
        return mb, head_sha

    def _list_tree(self, commit_sha: str, scope_path: Optional[str]) -> List[Tuple[str, str, int]]:
        """Return list of (blob_sha, repo_relative_path, size_bytes) for regular Terraform files."""
        args = ["ls-tree", "-r", "-l", "-z", "--full-tree", commit_sha]
        if scope_path:
            args.extend(["--", scope_path])
        raw = self._run_git(args)
        entries: List[Tuple[str, str, int]] = []
        for record in raw.split(b"\x00"):
            if not record:
                continue
            try:
                meta, path_bytes = record.split(b"\t", 1)
                path_str = path_bytes.decode("utf-8", errors="strict")
            except (ValueError, UnicodeDecodeError):
                continue
            parts = meta.decode("ascii", errors="replace").split()
            if len(parts) < 4:
                continue
            mode, obj_type, blob_sha, size_str = parts[0], parts[1], parts[2], parts[3]
            # Only read regular files (100644 / 100755); reject symlinks (120000) & submodules (160000)
            if mode not in ("100644", "100755") or obj_type != "blob":
                continue
            try:
                size_bytes = int(size_str)
            except ValueError:
                continue
            if path_str.endswith(_TERRAFORM_EXTENSIONS):
                entries.append((blob_sha, path_str, size_bytes))
        entries.sort(key=lambda item: item[1])
        return entries

    def _batch_read_blobs(self, blob_entries: List[Tuple[str, str, int]]) -> Tuple[Dict[str, str], List[Diagnostic], bool]:
        if not blob_entries:
            return {}, [], False

        diagnostics: List[Diagnostic] = []
        incomplete = False
        candidates = blob_entries
        if len(blob_entries) > self.max_files:
            candidates = blob_entries[: self.max_files]
            incomplete = True
            diagnostics.append(
                Diagnostic(
                    code="MAX_FILES_EXCEEDED",
                    severity="warning",
                    category="limits",
                    message=f"Snapshot contains {len(blob_entries)} Terraform files, exceeding limit of {self.max_files}.",
                    compromises_completeness=True,
                )
            )

        # Enforce file-size and total-size limits BEFORE buffering blob contents in memory
        selected: List[Tuple[str, str]] = []
        planned_total = 0
        for blob_sha, path_str, size_bytes in candidates:
            if size_bytes > self.max_file_bytes:
                incomplete = True
                diagnostics.append(
                    Diagnostic(
                        code="MAX_FILE_SIZE_EXCEEDED",
                        severity="warning",
                        category="limits",
                        file=path_str,
                        message=f"Skipped {path_str} ({size_bytes} bytes > {self.max_file_bytes} byte limit).",
                        compromises_completeness=True,
                    )
                )
                continue
            if planned_total + size_bytes > self.max_total_bytes:
                incomplete = True
                diagnostics.append(
                    Diagnostic(
                        code="MAX_SNAPSHOT_SIZE_EXCEEDED",
                        severity="warning",
                        category="limits",
                        file=path_str,
                        message=f"Total snapshot size limit ({self.max_total_bytes} bytes) reached at {path_str}.",
                        compromises_completeness=True,
                    )
                )
                break
            planned_total += size_bytes
            selected.append((blob_sha, path_str))

        if not selected:
            return {}, diagnostics, incomplete

        stdin_payload = "".join(f"{sha}\n" for sha, _ in selected).encode("ascii")
        raw = self._run_git(["cat-file", "--batch"], input_bytes=stdin_payload)

        files: Dict[str, str] = {}
        offset = 0
        n = len(raw)

        for blob_sha, path_str in selected:
            nl = raw.find(b"\n", offset)
            if nl == -1:
                incomplete = True
                diagnostics.append(
                    Diagnostic(
                        code="GIT_BATCH_READ_ERROR",
                        severity="error",
                        category="git",
                        file=path_str,
                        message=f"Unexpected EOF reading blob {blob_sha} for {path_str}",
                        compromises_completeness=True,
                    )
                )
                break

            header = raw[offset:nl].decode("ascii", errors="replace").strip()
            offset = nl + 1
            header_parts = header.split()
            if len(header_parts) < 3 or header_parts[1] != "blob":
                incomplete = True
                diagnostics.append(
                    Diagnostic(
                        code="GIT_OBJECT_MISSING",
                        severity="error",
                        category="git",
                        file=path_str,
                        message=f"Failed to read blob {blob_sha} for {path_str}: {header}",
                        compromises_completeness=True,
                    )
                )
                continue

            size = int(header_parts[2])
            content_bytes = raw[offset : offset + size]
            offset += size
            # cat-file --batch appends a single trailing LF after the object bytes
            if offset < n and raw[offset : offset + 1] == b"\n":
                offset += 1

            try:
                files[path_str] = content_bytes.decode("utf-8", errors="strict")
            except UnicodeDecodeError:
                incomplete = True
                diagnostics.append(
                    Diagnostic(
                        code="INVALID_FILE_ENCODING",
                        severity="warning",
                        category="encoding",
                        file=path_str,
                        message=f"File {path_str} is not valid UTF-8 and was skipped.",
                        compromises_completeness=True,
                    )
                )

        return files, diagnostics, incomplete

    def load_snapshot_files(
        self,
        commit_sha: str,
        revision_ref: str,
        scope_path: Optional[str] = None,
    ) -> GitLoadResult:
        self.ensure_git_repo()
        norm_scope = self.normalize_scope_path(scope_path)
        entries = self._list_tree(commit_sha, norm_scope)
        files, diagnostics, incomplete = self._batch_read_blobs(entries)
        if norm_scope and not entries:
            diagnostics.append(
                Diagnostic(
                    code="EMPTY_SCOPE",
                    severity="info",
                    category="scope",
                    message=f"No Terraform files found under scope '{norm_scope}' at revision {commit_sha[:8]}.",
                    compromises_completeness=False,
                )
            )
        return GitLoadResult(
            revision_sha=commit_sha,
            revision_ref=revision_ref,
            files=files,
            diagnostics=diagnostics,
            incomplete=incomplete,
        )
