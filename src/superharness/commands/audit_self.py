"""audit-self — validate superharness codebase health and protocol compliance.

Verification includes:
1. SQLite-only data access: No unauthorized raw YAML reads of state files.
2. Logging compliance: Use centralized logging_utils.get_logger.
3. Changelog hygiene: Ensure CHANGELOG.md exists and is append-only.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from superharness.logging_utils import get_logger
from superharness.engine.audit_rules import (
    check_yaml_reads,
    check_logging_compliance,
    check_changelog_hygiene
)

_log = get_logger("audit-self")

def run_audit_self(project_dir: str) -> int:
    """Run codebase static analysis checks."""
    print(f"Auditing superharness codebase: {project_dir}")
    src_dir = os.path.join(project_dir, "src", "superharness")
    
    all_issues = []
    
    print("Checking for unauthorized YAML state reads...")
    all_issues.extend(check_yaml_reads(src_dir, project_dir))
    
    print("Checking for logging compliance...")
    all_issues.extend(check_logging_compliance(src_dir, project_dir))
    
    print("Checking CHANGELOG.md hygiene...")
    all_issues.extend(check_changelog_hygiene(project_dir))

    if all_issues:
        for issue in all_issues:
            print(f"  [FAIL] {issue.rule_name}: {issue.message} in {issue.file_path}")
        print(f"\nAudit FAILED with {len(all_issues)} issue(s).")
        return 1
    
    print("\nAudit PASSED successfully.")
    return 0

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("project", nargs="?", default=".")
    args = parser.parse_args()
    sys.exit(run_audit_self(os.path.abspath(args.project)))
