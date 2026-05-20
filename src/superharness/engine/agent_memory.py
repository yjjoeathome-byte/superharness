"""Agent-writable memory — two-tier (global + per-project) learning system.

Adapted from Hermes agent MEMORY.md pattern. Superharness adaptation:
- Global tier: ~/.config/superharness/memory/ (machine-wide, all projects)
- Project tier: .superharness/memory/ (project-specific)
- Watcher injects both tiers into dispatch context
- Agents append to project memory during sessions
- Auto-promotion from project → global after N occurrences (Iteration 3)
"""
from __future__ import annotations

import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

GLOBAL_MEMORY_DIR = os.path.join(
    os.path.expanduser("~"), ".config", "superharness", "memory"
)

GLOBAL_MEMORY_FILES = ("patterns.md", "pitfalls.md", "conventions.md")
PROJECT_MEMORY_FILES = ("conventions.md", "decisions.md")


def global_memory_dir() -> str:
    """Return (and create if needed) the global memory directory."""
    os.makedirs(GLOBAL_MEMORY_DIR, exist_ok=True)
    return GLOBAL_MEMORY_DIR


def project_memory_dir(project_dir: str) -> str:
    """Return (and create if needed) the project memory directory."""
    pdir = os.path.join(project_dir, ".superharness", "memory")
    os.makedirs(pdir, exist_ok=True)
    return pdir


def _ensure_default_files(dirpath: str, filenames: tuple[str, ...]) -> None:
    """Create default memory files if they don't exist."""
    for fname in filenames:
        fpath = os.path.join(dirpath, fname)
        if not os.path.isfile(fpath):
            Path(fpath).write_text(f"# {fname.replace('.md', '').replace('_', ' ').title()}\n\n")


def ensure_global_memory() -> str:
    """Ensure global memory directory and default files exist."""
    gdir = global_memory_dir()
    _ensure_default_files(gdir, GLOBAL_MEMORY_FILES)
    return gdir


def ensure_project_memory(project_dir: str) -> str:
    """Ensure project memory directory and default files exist."""
    pdir = project_memory_dir(project_dir)
    _ensure_default_files(pdir, PROJECT_MEMORY_FILES)
    return pdir


def _prepend_timestamp(content: str) -> str:
    """Prepend an ISO date prefix if not already present."""
    if content.strip().startswith(("202", "203")):
        return content
    today = datetime.now().strftime("%Y-%m-%d")
    return f"{today}: {content}"


def append(project_dir: str, filename: str, content: str) -> None:
    """Append a memory entry to a project memory file.

    Called by agents during sessions to record learned patterns.
    The content is timestamped if not already dated.
    """
    ensure_project_memory(project_dir)
    fpath = os.path.join(project_memory_dir(project_dir), filename)
    entry = _prepend_timestamp(content.strip()) + "\n"
    with open(fpath, "a") as f:
        f.write(entry)
    logger.info("Agent memory appended to %s/%s", os.path.basename(project_dir), filename)


def append_global_override(override_dir: str, filename: str, content: str) -> None:
    """Append to global memory using a specific directory (for testing)."""
    os.makedirs(override_dir, exist_ok=True)
    fpath = os.path.join(override_dir, filename)
    if not os.path.isfile(fpath):
        Path(fpath).write_text(f"# {filename.replace('.md', '').title()}\n\n")
    entry = _prepend_timestamp(content.strip()) + "\n"
    with open(fpath, "a") as f:
        f.write(entry)


def _read_memory_file(filepath: str) -> str:
    """Read a memory file, returning non-header content."""
    if not os.path.isfile(filepath):
        return ""
    try:
        lines = Path(filepath).read_text().splitlines()
    except Exception:
        return ""
    # Skip header lines (starting with #)
    content_lines = [l for l in lines if not l.startswith("#") and l.strip()]
    return "\n".join(content_lines)


def get_dispatch_memory_context(project_dir: str) -> str:
    """Return memory content for injection into agent dispatch context.

    Reads global memory first (machine-wide patterns), then project memory
    (project-specific conventions/decisions). Returns a formatted string
    ready for inclusion in the dispatch prompt.
    """
    parts: list[str] = []

    # Global memory
    ensure_global_memory()
    global_content: list[str] = []
    for fname in GLOBAL_MEMORY_FILES:
        content = _read_memory_file(os.path.join(GLOBAL_MEMORY_DIR, fname))
        if content:
            global_content.append(content)

    if global_content:
        parts.append("## Global Learning (from all projects on this machine)")
        parts.append("\n".join(global_content))

    # Project memory
    if os.path.isdir(os.path.join(project_dir, ".superharness")):
        ensure_project_memory(project_dir)
        pdir = project_memory_dir(project_dir)
        local_content: list[str] = []
        for fname in PROJECT_MEMORY_FILES:
            content = _read_memory_file(os.path.join(pdir, fname))
            if content:
                local_content.append(content)

        if local_content:
            parts.append(f"\n## Project Memory ({os.path.basename(project_dir)})")
            parts.append("\n".join(local_content))

    return "\n".join(parts) if parts else ""


# ---------------------------------------------------------------------------
# Auto-promotion: project memory → global memory (Hermes adaptation)
# ---------------------------------------------------------------------------

PROMOTION_THRESHOLD = 3


def _count_pattern_occurrences(memory_dir: str, filename: str, pattern: str) -> int:
    """Count how many times a pattern appears in a memory file."""
    fpath = os.path.join(memory_dir, filename)
    if not os.path.isfile(fpath):
        return 0
    try:
        content = Path(fpath).read_text()
    except Exception:
        return 0
    # Count lines that contain the pattern (case-insensitive, stripped)
    count = 0
    pattern_lower = pattern.strip().lower()
    for line in content.splitlines():
        if pattern_lower in line.strip().lower():
            count += 1
    return count


def _is_project_specific(pattern: str, project_dir: str) -> bool:
    """Return True if the pattern contains project-specific path references."""
    norm_project = os.path.realpath(project_dir).lower()
    norm_pattern = pattern.lower()
    return norm_project in norm_pattern


def promote_to_global(
    project_dir: str,
    filename: str,
    *,
    global_override: str | None = None,
) -> bool:
    """Promote a memory file's patterns to global memory.

    Scans the given project memory file for patterns with ≥PROMOTION_THRESHOLD
    occurrences that are NOT project-specific, and copies them to the
    corresponding global memory file.

    Returns True if any patterns were promoted.
    """
    pdir = project_memory_dir(project_dir)
    fpath = os.path.join(pdir, filename)
    if not os.path.isfile(fpath):
        return False

    gdir = global_override or GLOBAL_MEMORY_DIR
    os.makedirs(gdir, exist_ok=True)
    gpath = os.path.join(gdir, filename)
    if not os.path.isfile(gpath):
        Path(gpath).write_text(f"# {filename.replace('.md', '').title()}\n\n")

    promoted_any = False

    try:
        lines = [l for l in Path(fpath).read_text().splitlines()
                 if l.strip() and not l.startswith("#")]
    except Exception:
        return False

    # Collect unique patterns with their counts
    from collections import Counter
    stripped = [line.strip() for line in lines]
    pattern_counts = Counter(stripped)

    for pattern, count in pattern_counts.most_common():
        if count < PROMOTION_THRESHOLD:
            continue
        if _is_project_specific(pattern, project_dir):
            continue
        # Check if already in global
        existing = Path(gpath).read_text()
        if pattern.strip().lower() in existing.lower():
            continue
        # Promote
        with open(gpath, "a") as f:
            f.write(pattern + "\n")
        logger.info("Promoted pattern to global memory: %s", pattern[:80])
        promoted_any = True

    return promoted_any


def promote_all_project_memory(project_dir: str) -> int:
    """Run promotion on all project memory files. Returns count of files with promotions."""
    promoted_files = 0
    for fname in PROJECT_MEMORY_FILES:
        if promote_to_global(project_dir, fname):
            promoted_files += 1
    return promoted_files
