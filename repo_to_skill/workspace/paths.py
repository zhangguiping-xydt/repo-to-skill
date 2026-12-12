from __future__ import annotations

from pathlib import Path


def resolve_target_and_output(target: Path, output: Path) -> tuple[Path, Path]:
    target_root = target.expanduser().resolve()
    output_root = output.expanduser().resolve()
    if not target_root.exists() or not target_root.is_dir():
        raise ValueError("target repository must be an existing directory")
    if output_root == target_root or target_root in output_root.parents:
        raise ValueError("output must be outside target repository")
    return target_root, output_root


def check_skill_destination(destination: Path, *inputs: Path) -> None:
    """Check the concrete skill directory, not just its output parent."""
    if destination.is_symlink():
        raise ValueError("skill destination must not be a symlink")
    resolved = destination.resolve()
    for source in inputs:
        root = source.resolve()
        if resolved.is_relative_to(root) or root.is_relative_to(resolved):
            raise ValueError(f"skill destination must not overlap an input directory: {destination}")
    if destination.exists():
        if not destination.is_dir():
            raise ValueError(f"skill destination must be a directory: {destination}")
        marker = destination / "SKILL.md"
        if any(destination.iterdir()) and (marker.is_symlink() or not marker.is_file()):
            raise ValueError(f"refusing to replace a non-skill directory: {destination}")
