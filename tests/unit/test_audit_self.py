from __future__ import annotations

import os
import pytest
from superharness.commands.audit_self import run_audit_self

def test_audit_self_detects_yaml_reads(tmp_path):
    # Setup a dummy project structure
    project_dir = tmp_path / "project"
    project_dir.mkdir()
    src_dir = project_dir / "src" / "superharness"
    src_dir.mkdir(parents=True)
    
    # Create a file with unauthorized YAML read (contract.yaml)
    bad_file = src_dir / "bad_file.py"
    bad_file.write_text("import yaml\ncontent = yaml.safe_load(open('contract.yaml'))")
    
    # Create a dummy CHANGELOG.md to pass existence check
    (project_dir / "CHANGELOG.md").write_text("# Changelog")
    
    # Run audit and expect failure (issues > 0)
    assert run_audit_self(str(project_dir)) == 1

def test_audit_self_detects_unauthorized_yaml_files(tmp_path):
    project_dir = tmp_path / "project"
    project_dir.mkdir()
    src_dir = project_dir / "src" / "superharness"
    src_dir.mkdir(parents=True)
    
    # Check for failures.yaml and decisions.yaml which are now also unauthorized
    bad_file = src_dir / "bad_file.py"
    bad_file.write_text("import yaml\nyaml.safe_load(open('failures.yaml'))")
    
    (project_dir / "CHANGELOG.md").write_text("# Changelog")
    
    assert run_audit_self(str(project_dir)) == 1

def test_audit_self_detects_direct_logging(tmp_path):
    project_dir = tmp_path / "project"
    project_dir.mkdir()
    src_dir = project_dir / "src" / "superharness"
    src_dir.mkdir(parents=True)
    
    # Create a file with direct logging import
    bad_file = src_dir / "bad_file.py"
    bad_file.write_text("import logging\n_log = logging.getLogger(__name__)")
    
    (project_dir / "CHANGELOG.md").write_text("# Changelog")
    
    assert run_audit_self(str(project_dir)) == 1

def test_audit_self_detects_missing_changelog(tmp_path):
    project_dir = tmp_path / "project"
    project_dir.mkdir()
    src_dir = project_dir / "src" / "superharness"
    src_dir.mkdir(parents=True)
    
    # Good file
    good_file = src_dir / "good_file.py"
    good_file.write_text("from superharness.logging_utils import get_logger\n_log = get_logger('test')")
    
    # NO CHANGELOG.md
    
    assert run_audit_self(str(project_dir)) == 1

def test_audit_self_passes_clean_project(tmp_path):
    project_dir = tmp_path / "project"
    project_dir.mkdir()
    src_dir = project_dir / "src" / "superharness"
    src_dir.mkdir(parents=True)
    
    # Good file
    good_file = src_dir / "good_file.py"
    good_file.write_text("from superharness.logging_utils import get_logger\n_log = get_logger('test')")
    
    # Create a dummy CHANGELOG.md
    (project_dir / "CHANGELOG.md").write_text("# Changelog")
    
    # In a clean tmp_path (not a git repo), git diff will skip gracefully
    assert run_audit_self(str(project_dir)) == 0

def test_audit_self_detects_changelog_deletion(tmp_path):
    project_dir = tmp_path / "project"
    project_dir.mkdir()
    src_dir = project_dir / "src" / "superharness"
    src_dir.mkdir(parents=True)
    
    # Initialize git repo
    import subprocess
    subprocess.run(["git", "init"], cwd=project_dir, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=project_dir, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=project_dir, check=True, capture_output=True)
    
    # Create and commit CHANGELOG.md
    changelog = project_dir / "CHANGELOG.md"
    changelog.write_text("line 1\nline 2\n")
    subprocess.run(["git", "add", "CHANGELOG.md"], cwd=project_dir, check=True, capture_output=True)
    env = os.environ.copy()
    env["ALLOW_MAIN_COMMIT"] = "1"
    subprocess.run(["git", "commit", "-m", "initial"], cwd=project_dir, check=True, capture_output=True, env=env)
    
    # Modify CHANGELOG.md by deleting a line
    changelog.write_text("line 2\n")
    
    # Run audit - should fail due to deletion
    assert run_audit_self(str(project_dir)) == 1
