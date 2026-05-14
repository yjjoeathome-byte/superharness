"""Logic for auditing codebase health and protocol compliance."""
from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass
from typing import List, Set

# Files allowed to read state YAMLs for ingestion or export purposes
_ALLOWED_YAML_READERS = {
    "migrate_yaml.py",
    "yaml_io.py",
    "yaml_helpers.py",
    "contract_io.py",
    "state_reader.py",
    "state_writer.py",
}

@dataclass
class AuditIssue:
    file_path: str
    rule_name: str
    message: str

def check_yaml_reads(src_dir: str, project_root: str) -> List[AuditIssue]:
    """Check for unauthorized YAML state reads."""
    issues = []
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
                        rel_path = os.path.relpath(path, project_root)
                        issues.append(AuditIssue(
                            file_path=rel_path,
                            rule_name="sqlite-only",
                            message=f"Unauthorized YAML read pattern '{pattern}'"
                        ))
    return issues

def check_logging_compliance(src_dir: str, project_root: str) -> List[AuditIssue]:
    """Check for centralized logging compliance."""
    issues = []
    for root, _, files in os.walk(src_dir):
        for file in files:
            if not file.endswith(".py") or file == "logging_utils.py":
                continue
            path = os.path.join(root, file)
            with open(path, "r", encoding="utf-8") as f:
                content = f.read()
                if "import logging" in content and "get_logger" not in content and "logging_utils" not in content:
                    rel_path = os.path.relpath(path, project_root)
                    issues.append(AuditIssue(
                        file_path=rel_path,
                        rule_name="logging-compliance",
                        message="Direct 'import logging' without centralized get_logger"
                    ))
    return issues

def check_changelog_hygiene(project_root: str) -> List[AuditIssue]:
    """Check CHANGELOG.md existence and append-only status."""
    issues = []
    changelog = os.path.join(project_root, "CHANGELOG.md")
    if not os.path.exists(changelog):
        issues.append(AuditIssue(
            file_path="CHANGELOG.md",
            rule_name="changelog-existence",
            message="CHANGELOG.md is missing"
        ))
        return issues

    try:
        result = subprocess.run(
            ["git", "diff", "-U0", "HEAD", "--", changelog],
            capture_output=True,
            text=True,
            cwd=project_root
        )
        if result.returncode == 0:
            deletions = [
                line for line in result.stdout.splitlines() 
                if line.startswith("-") and not line.startswith("---")
            ]
            if deletions:
                issues.append(AuditIssue(
                    file_path="CHANGELOG.md",
                    rule_name="changelog-append-only",
                    message=f"CHANGELOG.md is not append-only ({len(deletions)} deletions detected)"
                ))
    except Exception:
        pass # Gracefully skip if git is not available
        
    return issues
