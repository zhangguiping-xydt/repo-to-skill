from __future__ import annotations

import shutil
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

from repo_to_skill.workspace.paths import check_skill_destination

# Standard cross-agent skill install locations. Claude Code discovers skills in
# ~/.claude/skills; pi and other agents use ~/.agents/skills. Installing into
# both makes one generated skill usable by either runtime without manual copying.
AGENT_SKILL_DIRS: dict[str, Path] = {
    "claude-code": Path(".claude") / "skills",
    "agents": Path(".agents") / "skills",
}


def agent_skill_root(agent: str, home: Path | None = None) -> Path:
    """Return the skills directory for one agent under the given home."""
    if agent not in AGENT_SKILL_DIRS:
        raise ValueError(f"unknown agent target: {agent}")
    base = (home or Path.home()).expanduser()
    return base / AGENT_SKILL_DIRS[agent]


def install_skill(
    skill_root: Path,
    *,
    agents: list[str] | None = None,
    home: Path | None = None,
    protected_roots: tuple[Path, ...] = (),
) -> list[Path]:
    """Copy a generated skill directory into agent skill locations.

    Returns the installed destination directories. An existing skill with the
    same slug is replaced. The source skill directory is never modified.
    """
    skill_root = skill_root.expanduser().resolve()
    if not skill_root.is_dir():
        raise ValueError(f"skill directory does not exist: {skill_root}")

    selected = agents or list(AGENT_SKILL_DIRS)
    unknown = [agent for agent in selected if agent not in AGENT_SKILL_DIRS]
    if unknown:
        raise ValueError(f"unknown agent target(s): {', '.join(sorted(unknown))}")

    destinations = [agent_skill_root(agent, home) / skill_root.name for agent in selected]
    for destination in destinations:
        check_skill_destination(destination, skill_root, *protected_roots)

    with ExitStack() as staging, ExitStack() as rollback:
        copies: list[tuple[Path, Path]] = []
        for destination in destinations:
            destination.parent.mkdir(parents=True, exist_ok=True)
            workspace = Path(staging.enter_context(TemporaryDirectory(dir=destination.parent)))
            incoming = shutil.copytree(skill_root, workspace / "incoming")
            copies.append((incoming, destination))

        for incoming, destination in copies:
            if destination.exists():
                previous = destination.rename(incoming.parent / "previous")
                rollback.callback(previous.rename, destination)
            incoming.rename(destination)
            rollback.callback(destination.rename, incoming)
        rollback.pop_all()
    return destinations
