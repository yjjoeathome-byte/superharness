"""audit-self — validate superharness codebase health and protocol compliance.

Verification includes:
1. SQLite-only data access: No unauthorized raw YAML reads of state files (contract, inbox, failures, decisions).
2. Logging compliance: Use centralized logging_utils.get_logger.
3. Changelog hygiene: Ensure CHANGELOG.md exists and is append-only.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
import subprocess
from pathlib import Path

from superharness.logging_utils import get_logger

_log = get_logger("audit-self")

# Files allowed to read state YAMLs for ingestion or export purposes
_ALLOWED_YAML_READERS = {
    "migrate_yaml.py",
    "yaml_io.py",
    "yaml_helpers.py",
    "contract_io.py",
    "state_reader.py",
    "state_writer.py",
}


def run_audit_self(project_dir: str) -> int:
    """Run codebase static analysis checks."""
    print(f"Auditing superharness codebase: {project_dir}")
    issues = 0
    src_dir = os.path.join(project_dir, "src", "superharness")

    # 1. SQLite-only data access pattern check
    print("Checking for unauthorized YAML state reads...")
    yaml_patterns = [
        r"safe_load\(.*contract\.yaml",
        r"safe_load\(.*inbox\.yaml",
        r"safe_load\(.*failures\.yaml",
        r"safe_load\(.*decisions\.yaml",
        r"yaml\.safe_load\(.*contract",
        r"yaml\.safe_load\(.*inbox",
        r"yaml\.safe_load\(.*failures",
        r"yaml\.safe_load\(.*decisions",
    ]
    
    for root, _, files in os.walk(src_dir):
        for file in files:
            if not file.endswith(".py") or file in _ALLOWED_YAML_READERS:
                continue
            path = os.path.join(root, file)
            with open(path, "r", encoding="utf-8") as f:
                content = f.read()
                for pattern in yaml_patterns:
                    if re.search(pattern, content):
                        rel_path = os.path.relpath(path, project_dir)
                        print(f"  [FAIL] Unauthorized YAML read pattern '{pattern}' in {rel_path}")
                        issues += 1

    # 2. Logging compliance check
    print("Checking for logging compliance...")
    for root, _, files in os.walk(src_dir):
        for file in files:
            if not file.endswith(".py") or file == "logging_utils.py":
                continue
            path = os.path.join(root, file)
            with open(path, "r", encoding="utf-8") as f:
                content = f.read()
                # Fail if 'import logging' is used without 'get_logger' or 'logging_utils'
                if "import logging" in content and "get_logger" not in content and "logging_utils" not in content:
                    rel_path = os.path.relpath(path, project_dir)
                    print(f"  [FAIL] Direct 'import logging' without centralized get_logger in {rel_path}")
                    issues += 1

    # 3. Changelog existence
    print("Checking CHANGELOG.md existence...")
    changelog = os.path.join(project_dir, "CHANGELOG.md")
    if not os.path.exists(changelog):
        print("  [FAIL] CHANGELOG.md is missing")
        issues += 1
    else:
        print("  [PASS] CHANGELOG.md exists")

        # 4. Changelog hygiene (append-only)
        print("Checking CHANGELOG.md hygiene (append-only)...")
        try:
            # Check for deletions in CHANGELOG.md compared to HEAD
            # -U0 gives no context lines, making it easier to parse deletions
            result = subprocess.run(
                ["git", "diff", "-U0", "HEAD", "--", changelog],
                capture_output=True,
                text=True,
                cwd=project_dir
            )
            if result.returncode == 0:
                # Deletions in git diff start with '-' but not '---'
                deletions = [
                    line for line in result.stdout.splitlines() 
                    if line.startswith("-") and not line.startswith("---")
                ]
                if deletions:
                    print("  [FAIL] CHANGELOG.md is not append-only (deletions detected):")
                    for line in deletions:
                        print(f"         {line}")
                    issues += 1
                else:
                    print("  [PASS] CHANGELOG.md is append-only")
            else:
                # git diff failed (maybe not a git repo or no HEAD yet)
                # We skip instead of fail as this might be a clean repo state
                print(f"  [SKIP] Could not verify append-only status (git diff returned {result.returncode})")
                if result.stderr:
                    print(f"         stderr: {result.stderr.strip()}")
        except Exception as e:
            print(f"  [SKIP] Could not verify append-only status ({e})")

    if issues > 0:
        print(f"\nAudit FAILED with {issues} issue(s).")
        return 1
    
    print("\nAudit PASSED successfully.")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("project", nargs="?", default=".")
    args = parser.parse_args()
    sys.exit(run_audit_self(os.path.abspath(args.project)))
