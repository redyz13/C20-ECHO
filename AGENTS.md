# Repository instructions

Read [the ground truth entry point](docs/ground-truth/README.md) and the approved [Engineering Standards](docs/ground-truth/engineering/tech-stack.md). Use the Document Register and MT through `tools/harness/context.py` for task-specific sources. Use the original PDF/XLSX only when a material discrepancy remains after reading the extracted specification and known issues. Keep personal data out of prompts and reports.

Work on the assigned Issue and its exact approved plan. Preserve the SDD subsystem boundaries and the prescribed DPD patterns. Keep product code and implementation tests within the approved paths. Independent tests belong in `frontend/tests/independent/` or an `independent` package under `backend/src/test/`. An implementation agent may read these tests and may not change them.

The ground truth, sources, workflow and harness, agent instructions, build and quality configuration require separately authorized governance changes. Use synthetic data, deterministic clocks, and the same check entry points as CI. Report observed checks and unresolved obligations with their identifiers. Never approve a plan or merge the PR on behalf of a maintainer.
