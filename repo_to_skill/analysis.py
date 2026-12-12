from __future__ import annotations

from pathlib import Path

from repo_to_skill.reverse.callable_capabilities import build_callable_capabilities
from repo_to_skill.reverse.capability_evidence import build_capability_evidence
from repo_to_skill.reverse.capability_graph import build_capability_graph
from repo_to_skill.reverse.confidence_report import build_confidence_report
from repo_to_skill.reverse.project_profile import build_project_profile
from repo_to_skill.reverse.skill_spec import build_skill_spec
from repo_to_skill.reverse.verification import verify_static_outputs
from repo_to_skill.scanner.filesystem import scan_repository
from repo_to_skill.workspace.store import ArtifactStore


def run_analysis(target: Path, output: Path) -> tuple[Path, str]:
    store = ArtifactStore(target, output)
    scan = scan_repository(store.target_root)
    profile = build_project_profile(scan, store.target_root)
    callable_capabilities = build_callable_capabilities(scan, store.target_root)
    evidence = build_capability_evidence(profile, scan, interfaces=callable_capabilities.interfaces)
    graph = build_capability_graph(evidence)
    spec = build_skill_spec(profile, graph)
    verification = verify_static_outputs(evidence, graph, spec)
    confidence_report = build_confidence_report(profile, evidence, verification)

    store.write_json("scan.json", scan)
    store.write_json("profile.json", profile)
    store.write_json("capability_evidence.json", evidence)
    store.write_json("capability_graph.json", graph)
    store.write_yaml("skill_spec.yaml", spec)
    store.write_json("verification_report.json", verification)
    store.write_markdown("confidence-report.md", confidence_report)
    store.write_json("callable_capabilities.json", callable_capabilities)
    return store.output_root, verification.status
