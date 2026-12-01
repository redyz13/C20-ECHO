# TP — Test Plan

Source: `C20_E.C.H.O._TP.pdf`, v1.0.0 (2026-11-28), §§1–9, 11, pp. 5–9, 22. System test design is specified in §10, pp. 10–21; concrete test specifications are in TCS.

## Scope and coverage (§§1–5)

Verify E.C.H.O. against the functional requirements and constraints in RAD, subsystem architecture in SDD and design patterns in DPD. The selected system-test areas are:

| Area | Feature |
|---|---|
| Gestione Accesso | Autenticazione utente; Accesso Caller minorenne |
| Gestione Utenti | Verifica abilitazioni Helper e Supervisor |
| Gestione Aiuto | Richiesta di aiuto e matching |
| Gestione della Comunicazione | Chiusura sessione e feedback obbligatorio |
| Gestione Safe Escalation | Attivazione e gestione della Safe Escalation |

Cover all high-priority functional requirements. Include lower-priority functionality involved in the selected use-case flows. The planned cases are mandatory verification obligations, not an exhaustive suite. Add justified tests for coverage gaps, non-functional constraints, integration, edge cases and regressions without changing the expected behavior defined by the baseline.

A case passes if observed behavior matches its oracle, including expected refusals and errors; otherwise it fails. Analyze failed tests and document detected faults. The oracle is based on the applicable requirements.

## Test approach (§6)

| Level | Scope and approach |
|---|---|
| Unit | Isolated software units; backend service tests with JUnit 5 and Mockito, mocking DAOs and other dependencies; frontend tests with Jest and React Native Testing Library. |
| Integration | Interactions between components, including client–server communication, persistence and simulated external-service interfaces. |
| System | Conformance to RAD; Category Partition with categories, choices, constraints and selected frames (up to ten per area in TP §10). `[error]` denotes an isolated choice; `[if …]` specifies applicability. The selection limit applies to the documented frames, not to the executable test suite. |
| Regression | Rerun relevant tests after defect corrections and system changes. |

## Entry, suspension and completion (§7)

- Unit and integration testing starts progressively as the relevant components become available.
- System testing starts after target subsystems have been completed and integrated, the test environment configured and test case specifications approved.
- Suspend affected verification if blocking faults, environment unavailability or test specification errors prevent execution. Resume once the blocking conditions have been resolved.
- Complete testing after all planned cases have been executed, blocking faults resolved and the final results report produced.

## Responsibilities (§8)

Backend and frontend development groups are responsible for preparing and executing tests for their components. Integration and system testing are collaborative activities coordinated by the Project Managers. Agent-level execution, independence, evidence and repair responsibilities are governed by the harness.

## Test environment (§9.1)

Reproduce the three-tier architecture and centralized deployment described in SDD:

- Local development/test computers, with multiple concurrent client instances for actor interactions.
- Java Spring application server accessible via HTTPS REST APIs.
- Dedicated PostgreSQL test instance, separate from development and populated with synthetic data.
- Mock SPID/CIE, partner entities, emergency services and geolocation, instantiated through the DPD Abstract Factory (`RNF_I_1`).
- React Native Web on the latest two versions of Chrome and Firefox, and emulators with different screen widths (`RNF_U_4`).
- WebRTC infrastructure with STUN/TURN support as specified in SDD.
- GitHub Actions for automated builds and tests on pushes and pull requests.

## Tools (§§6, 9.2)

| Tool | Use |
|---|---|
| JUnit 5 | Backend service unit tests |
| Mockito | Mock DAOs and external-service interfaces |
| Maven | Build and automated test execution |
| Jest and React Native Testing Library | TypeScript UI component tests |
| ESLint and Prettier | Frontend static analysis and formatting |
| Postman | Manual REST API verification |
| GitHub Actions | Continuous integration and automated test execution |

Additional justified test tooling is permitted within the approved engineering standards and verification obligations. Postman is specified for manual API checks, not as the sole integration-test mechanism.

## Execution schedule and CI (§11)

- Implement and execute unit and integration tests alongside the corresponding functionality.
- On every push and pull request, automatically build the system and execute the full automated test suite. Prevent merging pull requests that fail mandatory pipeline checks.
- On successful pipeline runs, generate and retain frontend/backend build artifacts and test reports accessible to the team.
- After implementation, execute the prescribed system cases and rerun relevant tests after defect corrections to detect regressions.
- Complete testing before project delivery.

## Related specifications

- [RAD](../../requirements/rad/)
- [SDD](../../architecture/sdd/)
- [DPD](../../architecture/dpd/)
- [Technology Stack](../../engineering/tech-stack.md)
- [Coding Conventions](../../engineering/coding-conventions.md)
