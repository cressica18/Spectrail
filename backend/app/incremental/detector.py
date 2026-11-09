"""
backend/app/incremental/detector.py
===================================
Git-based change detection with safe full-analysis fallback.

Detects added, modified, deleted, and renamed files using git diff.
Falls back to full analysis when Git history is unavailable, in detached
HEAD states, or when diff operations fail.
"""

from __future__ import annotations

import hashlib
import logging
import subprocess
from pathlib import Path
from typing import Any

from backend.app.incremental.schemas import ChangeType, FileChange, ChangeSet

logger = logging.getLogger(__name__)


class ChangeDetector:
    """
    Detects changes in a Git repository using git diff.
    
    Falls back to full analysis when:
    - Not a Git repository
    - No Git history available
    - Git commands fail
    - Working tree is in an unexpected state
    """

    def __init__(self, repo_dir: Path):
        self.repo_dir = repo_dir.resolve()

    def detect_changes(
        self,
        base_ref: str | None = None,
        head_ref: str | None = None,
    ) -> ChangeSet:
        """
        Detect changes between base_ref and head_ref (or working tree).
        
        Args:
            base_ref: Base git reference (commit/branch). If None, compares
                      against HEAD or triggers full analysis.
            head_ref: Head git reference. If None, uses working tree.
        
        Returns:
            ChangeSet with detected changes or full-analysis fallback.
        """
        # Check if it's a git repo
        if not self._is_git_repo():
            return ChangeSet(
                base_ref=base_ref,
                head_ref=head_ref,
                changes=[],
                has_git_history=False,
                requires_full_analysis=True,
                reason="Not a Git repository - falling back to full analysis",
            )

        # Try to detect changes
        try:
            if base_ref is None:
                # Try to compare working tree with HEAD
                return self._diff_working_tree()
            else:
                return self._diff_refs(base_ref, head_ref)
        except Exception as e:
            logger.warning(f"Git diff failed: {e}, falling back to full analysis")
            return ChangeSet(
                base_ref=base_ref,
                head_ref=head_ref,
                changes=[],
                has_git_history=True,
                requires_full_analysis=True,
                reason=f"Git diff failed: {e} - falling back to full analysis",
            )

    def _is_git_repo(self) -> bool:
        """Check if directory is a Git repository."""
        try:
            result = subprocess.run(
                ["git", "-C", str(self.repo_dir), "rev-parse", "--git-dir"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=5,
            )
            return result.returncode == 0
        except Exception:
            return False

    def _diff_working_tree(self) -> ChangeSet:
        """Compare working tree with HEAD."""
        try:
            # Check if HEAD exists
            result = subprocess.run(
                ["git", "-C", str(self.repo_dir), "rev-parse", "HEAD"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=5,
            )
            if result.returncode != 0:
                return ChangeSet(
                    has_git_history=False,
                    requires_full_analysis=True,
                    reason="No HEAD commit available - falling back to full analysis",
                )

            # Get diff
            result = subprocess.run(
                ["git", "-C", str(self.repo_dir), "diff", "--name-status", "-M", "HEAD"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=10,
            )
            if result.returncode != 0:
                return ChangeSet(
                    has_git_history=True,
                    requires_full_analysis=True,
                    reason="Git diff failed - falling back to full analysis",
                )

            changes = self._parse_name_status(result.stdout.decode())
            return ChangeSet(
                base_ref="HEAD",
                head_ref="WORKTREE",
                changes=changes,
                has_git_history=True,
                requires_full_analysis=False,
            )
        except subprocess.TimeoutExpired:
            return ChangeSet(
                has_git_history=True,
                requires_full_analysis=True,
                reason="Git diff timeout - falling back to full analysis",
            )

    def _diff_refs(self, base_ref: str, head_ref: str | None) -> ChangeSet:
        """Compare two git references."""
        try:
            head_ref = head_ref or "HEAD"
            result = subprocess.run(
                ["git", "-C", str(self.repo_dir), "diff", "--name-status", "-M", base_ref, head_ref],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=10,
            )
            if result.returncode != 0:
                return ChangeSet(
                    base_ref=base_ref,
                    head_ref=head_ref,
                    has_git_history=True,
                    requires_full_analysis=True,
                    reason="Git diff between refs failed - falling back to full analysis",
                )

            changes = self._parse_name_status(result.stdout.decode())
            return ChangeSet(
                base_ref=base_ref,
                head_ref=head_ref,
                changes=changes,
                has_git_history=True,
                requires_full_analysis=False,
            )
        except subprocess.TimeoutExpired:
            return ChangeSet(
                base_ref=base_ref,
                head_ref=head_ref,
                has_git_history=True,
                requires_full_analysis=True,
                reason="Git diff timeout - falling back to full analysis",
            )

    def _parse_name_status(self, output: str) -> list[FileChange]:
        """Parse git diff --name-status output."""
        changes = []
        for line in output.strip().split('\n'):
            if not line.strip():
                continue
            parts = line.split('\t')
            status = parts[0]
            
            if status.startswith('A'):
                path = parts[1]
                changes.append(FileChange(
                    path=path,
                    change_type=ChangeType.ADDED,
                    content_hash=self._hash_file(path),
                ))
            elif status.startswith('M'):
                path = parts[1]
                changes.append(FileChange(
                    path=path,
                    change_type=ChangeType.MODIFIED,
                    content_hash=self._hash_file(path),
                ))
            elif status.startswith('D'):
                path = parts[1]
                changes.append(FileChange(
                    path=path,
                    change_type=ChangeType.DELETED,
                ))
            elif status.startswith('R'):
                old_path = parts[1]
                new_path = parts[2]
                changes.append(FileChange(
                    path=new_path,
                    change_type=ChangeType.RENAMED,
                    old_path=old_path,
                    content_hash=self._hash_file(new_path),
                ))
            else:
                if len(parts) >= 2:
                    path = parts[1]
                    changes.append(FileChange(
                        path=path,
                        change_type=ChangeType.UNKNOWN,
                        content_hash=self._hash_file(path),
                    ))
        
        return changes

    def _hash_file(self, rel_path: str) -> str | None:
        """Compute SHA-256 hash of file content."""
        try:
            full_path = self.repo_dir / rel_path
            if not full_path.exists():
                return None
            content = full_path.read_bytes()
            return hashlib.sha256(content).hexdigest()
        except Exception:
            return None


def detect_changes(repo_dir: Path, base_ref: str | None = None, head_ref: str | None = None) -> ChangeSet:
    """Convenience function to detect changes."""
    detector = ChangeDetector(repo_dir)
    return detector.detect_changes(base_ref, head_ref)
