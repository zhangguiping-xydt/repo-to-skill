# Architecture

repo-to-skill is a local-first CLI. It performs local scanning of a target repository and does not upload source code. All inputs and outputs stay on the user's machine unless the user separately decides to share them.

## Pipeline

1. `doctor` checks local runtime readiness.
2. `analyze` reads a local repository and emits an artifact chain.
3. `generate` converts the artifact chain into a reviewable AI coding agent skill pack.
4. `validate` checks required files, safety metadata, helper script restrictions, and path leaks.
5. `compose` runs analyze -> generate -> validate in one local command.
6. `eval` runs deterministic local regression cases.

## Analysis artifacts

The artifact chain is explicit and reviewable:

- `scan.json`
- `profile.json`
- `callable_capabilities.json`
- `capability_evidence.json`
- `capability_graph.json`
- `skill_spec.yaml`
- `verification_report.json`
- `confidence-report.md`

`analyze`, `compose`, and `eval` use the same analysis pipeline. Detected HTTP handlers
contribute an `http_interfaces` entry to `capability_evidence.json`, even in a single-file
service with no package metadata. The entry lists up to eight source paths; the full
interface inventory stays in `callable_capabilities.json`. Importing a framework alone
does not count as a handler. If static verification fails, check `verification_report.json`.

## Storage model

repo-to-skill does not require a remote database. It writes normal files to local output directories.

repo-to-skill does not use a vector database by default. A vector database can be considered later as an optional extension for larger repositories, but it is not required by the MVP architecture.

## Scale and scanner limits

The scanner has no hard total-line limit. It has been verified on a large enterprise repository with 4,459 scanned files, about 940k scanned lines, and about 569k source lines.

Scale is controlled by deterministic pruning rather than remote indexing: binary files, symlinks, sensitive files, dependency folders, generated artifacts, local run artifacts, and files larger than 1 MiB are skipped. Runtime depends mainly on file count, disk speed, and the amount of generated content left in the checkout.

## Repository write boundary

repo-to-skill does not modify the target repository. The analyze/generate output must be outside the target repository. This keeps generated artifacts, eval workspaces, and skill output separate from source code.

## Business SkillOps boundary

The open-source architecture borrows the transparent artifact flow from Business SkillOps: artifact chain, capability evidence, capability graph, skill spec, and verification report.

It does not connect to CapabilityRegistry/FastAPI/runtime hot registration. It is also not multi-agent-dev external_skills hot loading. Generated skills are local files that humans can review, install, and validate explicitly.
