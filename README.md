# 💜 E.C.H.O. — Empathy, Connection, Help and Orientation

## 📌 Overview

**E.C.H.O.** is a cross-platform application for emotional listening and orientation, developed as part of the **Software Project Management (Gestione dei Progetti Software)** course at the University of Salerno.

The platform connects people experiencing emotional or personal difficulties with trained volunteers affiliated with partner organizations. It provides a confidential space for text and audio conversations, with dedicated access mechanisms for minors and procedures for involving Supervisors when a situation requires additional support.

E.C.H.O. is designed as a first point of contact, not as a substitute for psychological care, healthcare professionals or emergency services. The project implements an academic prototype using simulated external services.

---

## 🎯 Goals

The project aims to:

- Reduce barriers to emotional support, particularly for adolescents and young adults;
- Match requests for listening sessions with available and appropriately qualified volunteers;
- Protect minors through differentiated access and authorization procedures;
- Preserve pseudonymity and minimize the disclosure of personal information;
- Support continuous listening during critical situations through dedicated escalation and fallback procedures;
- Maintain traceability of sensitive operations without recording private conversations.

---

## 🫂 User Roles

| Role | Responsibilities and functionality |
|---|---|
| **Caller** | Requests a listening session, selects thematic categories and a communication channel, manages personal information and submits anonymous feedback. |
| **Guest Caller (SAP)** | Accesses listening sessions through the Safe Access Path without creating a registered account or obtaining parental authorization. |
| **Helper** | Manages availability, receives listening proposals, conducts sessions, reports misuse of the SAP and activates Safe Escalation when needed. |
| **Supervisor** | Manages Helper qualifications within the affiliated organization, handles escalations and reviews authorized reports. |

---

## 🔧 Main Features

### ⛔ Access and Minor Protection

Ordinary access uses simulated **SPID/CIE** digital identity services. Registered minor Callers require parental authorization, which does not grant parents access to their requests or conversations. Callers under 14 cannot complete registration and are directed towards alternative resources.

The **Safe Access Path (SAP)** provides a separate guest flow for Callers aged 14–17 who experience difficulties involving their parents or guardians. It uses an age and eligibility questionnaire instead of ordinary identity verification and parental authorization.

SAP access is subject to installation-scoped usage limits. An authorized Helper can report misuse after a session, resulting in a persistent restriction on that installation. This mechanism does not rely on hardware fingerprinting.

### 🧩 Listening Requests and Matching

A Caller selects one or more thematic categories, optionally describes the situation, and chooses between text chat and audio.

The matching process considers:

- Helper availability and thematic qualifications;
- Specific eligibility to support minors;
- Previous affinity feedback from the same registered Caller, where available.

The request is proposed to a group of eligible Helpers. The first valid acceptance determines the assignment, and the remaining proposals are withdrawn. If nobody accepts, the search continues with other eligible Helpers until the waiting period expires or no candidates remain. SAP matching does not use personal feedback history.

### 💬 Real-Time Communication and Feedback

Caller and Helper interact using system-generated nicknames through **WebRTC** text data channels and audio tracks. Session recovery uses temporary client-side state without persistent storage of conversation content.

Ordinary sessions require anonymous affinity feedback on a 1–5 scale after closure. The Caller can also report technical issues or intentional, unagreed interruptions. Repeated interruption reports can trigger a notification to Supervisors.

SAP sessions are exempt from mandatory feedback. Video calls and audio recording are outside the project scope.

### 🛟 Safe Escalation and Fallback

During an active session, the assigned Helper can request intervention from a Supervisor when the situation exceeds their competence.

```text
Safe Escalation request
        ↓
Automatic Supervisor assignment
        ↓
Confirmation / reassignment / fallback
        ↓
Internal resolution or external service handover
```

If a Supervisor does not confirm within the configured interval, the request is reassigned. When no Supervisor is available, a fallback procedure allows the Helper to continue listening, provide appropriate guidance or initiate a simulated emergency handover.

Voluntary session closure is prevented while an escalation is active. Only strictly necessary available information may be disclosed to the simulated external service. Fallback interventions require a report describing the actions taken and their reasons, accessible to authorized Supervisors.

---

## 🪢️ Software Architecture

E.C.H.O. follows a **three-tier architecture**, with a shared cross-platform client, a Java backend and a relational database.

```text
Presentation tier
  React Native / Expo (Web, Android, iOS)
        │ REST + WebSocket signaling
        ▼
Application tier
  Spring Boot / Spring Security
        │ Spring Data JPA
        ▼
Data tier
  PostgreSQL / Flyway

Caller client ← WebRTC (text / audio) → Helper client
                  ICE / STUN / TURN
```

The backend manages authorization, business rules, matching, session metadata and escalation. WebSocket is used for application events and WebRTC signaling; conversation content is exchanged through WebRTC rather than through the application backend. TURN provides relay connectivity when needed.

### 🛠️ Technology Stack

| Area | Technologies |
|---|---|
| Frontend | React Native, Expo, TypeScript, Expo Router, React Native Paper, TanStack Query |
| Backend | Java 21, Spring Boot, Spring Security, Spring WebSocket, Maven |
| Database | PostgreSQL, Spring Data JPA, Hibernate, Flyway |
| API | REST, JSON, OpenAPI, generated TypeScript client |
| Communication | WebRTC, react-native-webrtc, ICE/STUN/TURN, coturn |
| Infrastructure | Docker, Docker Compose, Nginx |
| Testing | JUnit 5, Mockito, Testcontainers, Jest, React Native Testing Library |
| CI/CD and delivery | GitHub Actions, GitHub Pages, Expo EAS Build |

---

## 📁 Repository Structure

```text
C20-ECHO/
├── backend/              # Spring Boot application and database migrations
├── frontend/             # Expo application, shared UI and client tests
├── contracts/            # OpenAPI specification
├── docs/
│   ├── sources/          # Original technical project documents
│   └── ground-truth/     # Structured specifications and engineering standards
├── infra/                # Local deployment, TURN and infrastructure scripts
├── tools/
│   ├── ci/               # Build and verification entry point
│   └── harness/          # Agentic workflow and evidence validation
├── tests/                # Harness regression tests
├── .github/              # Workflows and repository policies
└── compose.yaml          # Local application stack
```

---

## 📚 Project Documentation

- [User and Installation Manual (Italian, PDF)](docs/sources/C20_E.C.H.O._MUINST.pdf)


The software is developed against a versioned requirements and design baseline. The original documents are stored in [`docs/sources/`](docs/sources/), with structured, traceable representations in [`docs/ground-truth/`](docs/ground-truth/).

| Document | Content |
|---|---|
| [RAD](docs/sources/C20_E.C.H.O._RAD.pdf) — Requirements Analysis Document | Functional and non-functional requirements, scenarios, use cases and analysis models |
| [SDD](docs/sources/C20_E.C.H.O._SDD.pdf) — System Design Document | Architecture, design goals, trade-offs, subsystems and deployment |
| [DPD](docs/sources/C20_E.C.H.O._DPD.pdf) — Design Pattern Document | Abstract Factory and State |
| [MT](docs/sources/C20_E.C.H.O._MT.xlsx) — Traceability Matrix | Relationships between requirements, analysis models, design and verification |
| [TP](docs/sources/C20_E.C.H.O._TP.pdf) — Test Plan | Testing strategy, environments, responsibilities and acceptance criteria |
| [TCS](docs/sources/C20_E.C.H.O._TCS.pdf) — Test Case Specification | Detailed test procedures and expected results |

The [document register](docs/ground-truth/document-register.yaml) identifies the baseline versions. The [engineering standards](docs/ground-truth/engineering/) define the technology stack, coding conventions and UI design system.

---

## 🧪 Testing and CI/CD

The Test Plan adopts unit, integration, system and regression testing. The **Category Partition** methodology is used to derive system tests from the specified use-case flows.

The TCS defines 44 prescribed cases across six test items:

| Test item | Cases |
|---|---:|
| User authentication | 4 |
| Minor Caller access | 9 |
| Helper qualifications and Supervisor verification | 10 |
| Listening requests and matching | 6 |
| Session closure and mandatory feedback | 5 |
| Safe Escalation | 10 |
| **Total** | **44** |

Additional independent tests address authorization, persistence, concurrency, error handling and non-functional requirements. The CI suite also includes browser checks and media verification when the corresponding independent tests are present.

The [CI workflow](.github/workflows/ci.yml) runs builds, automated tests, linting, formatting, type checking, API contract validation, migration checks and infrastructure validation. It retains structured execution evidence, JUnit reports and verified build artifacts. Successful main-branch builds can publish the static frontend through GitHub Pages when deployment is enabled.

### 🤖 Agent-Assisted Development

The project uses a specification-driven agentic workflow based on GitHub Issues, Copilot and a custom harness. Planning, implementation, independent testing and review are separated into distinct responsibilities, with human approval and intervention at defined stages. See [`tools/harness/`](tools/harness/) and [the harness documentation](.github/harness/).

---

## 🐳 Local Deployment

The local environment is managed through Docker Compose and the
Python bootstrap script provided in `infra/local.py`.

**Requirements:** Git, Python 3, Docker and Docker Compose v2.

```bash
git clone https://github.com/redyz13/C20-ECHO.git
cd C20-ECHO
python infra/local.py up
```

The Compose stack consists of four services:

| Service | Component | Default endpoint |
|---|---|---|
| `frontend` | Expo web build / Nginx | http://localhost:3000 |
| `backend` | Spring Boot | http://localhost:8080 |
| `postgres` | PostgreSQL 17 | Internal network |
| `turn` | coturn | localhost:3478 |

Database initialization and schema migrations are managed by Flyway.
PostgreSQL is isolated within the persistence network and is not
exposed to the host.

### ⚙️ Environment Configuration

The default configuration is defined in `compose.yaml`.
The following environment variables allow local deployment customization:

| Variable | Default |
|---|---|
| `COMPOSE_PROJECT_NAME` | `echo-local` |
| `ECHO_FRONTEND_PORT` | `3000` |
| `ECHO_BACKEND_PORT` | `8080` |
| `ECHO_PUBLIC_API_URL` | `http://localhost:8080` |
| `ECHO_PUBLIC_WS_URL` | `ws://localhost:8080/ws/signaling` |
| `ECHO_PUBLIC_BASE_PATH` | Empty |
| `ECHO_TURN_URL` | `turn:localhost:3478?transport=udp` |
| `ECHO_TURN_EXTERNAL_IP` | `127.0.0.1` |
| `ECHO_SIMULATION_DEMO_IDENTITIES_ENABLED` | `true` |

Frontend API and WebSocket endpoints are injected at build time.
Changes to these parameters require rebuilding the frontend.

The bootstrap script generates and manages file-mounted secrets
under:

```text
infra/.local/
├── db-password
├── encryption-key
└── turn-secret
```

These files contain the database credential, application encryption
key and TURN shared secret respectively. They are excluded from
version control and retained across container restarts.

### 🔄 Lifecycle Management

```bash
python infra/local.py up       # Build and start
python infra/local.py status   # Service status
python infra/local.py down     # Stop and remove containers
```

Backend health:

```text
http://localhost:8080/actuator/health
```

PostgreSQL data is persisted through the `pgdata` Docker volume.
The volume and local secret files are preserved during normal
shutdown and subsequent builds.

### Demo with synthetic data

From the repository root, start the demo with `ECHO_DEMO_SEED=true python3 infra/local.py up` on macOS. In PowerShell, set `$env:ECHO_DEMO_SEED = 'true'` and run `python infra/local.py up`. Existing records are preserved.

| Demo identity | What to try |
|---|---|
| Caller maggiorenne or Caller maggiorenne 2 | Request a text or audio session, then send anonymous feedback |
| Caller minorenne 1 or 2 | Choose ages 14–17 and complete the simulated parental authorization |
| Guest (Safe Access Path) | Choose ages 14–17, accept the notice and indicate that involving a parent or guardian is difficult |
| Helper | Supports Ansia and Solitudine, including minors |
| Helper 2 · Ansia adulti | Supports Ansia for adults |
| Helper 3 · Solitudine | Supports Solitudine, including minors, with availability starting at 07:00 |
| Supervisor or Supervisor 2 | Manage Helper qualifications, Safe Escalation and reports |

Helper and Supervisor use the demo partner code `ECHO-PARTNER`. Open a separate browser profile for each participant, since tabs in the same profile share a session. For an audio session, enable the microphone on both sides.

With an active Supervisor, trigger **Safe Escalation** from the Helper session and confirm it from the Supervisor area. With no available Supervisor, the Helper can continue the session, fill in a fallback report or simulate a handover. Use `ECHO_DEMO_HANDOVER=NEGATIVE` or `ECHO_DEMO_HANDOVER=ERROR` to demonstrate alternative outcomes and restart the stack. Restore `SUCCESS` for the confirmed outcome.

---

## 🛰️ GitHub Pages Deployment

The static web application is deployed through GitHub Pages:

**https://redyz13.github.io/C20-ECHO/**

The Pages deployment supports a local-backend demonstration mode,
in which the hosted frontend communicates directly with a
loopback-bound backend.

```bash
python infra/local.py up --server-only --pages-origin https://redyz13.github.io
```

This configuration starts PostgreSQL, Spring Boot and coturn
without the local Nginx frontend.

### Deployment Variables

GitHub Actions uses the following repository variables:

| Variable | Purpose |
|---|---|
| `ECHO_PAGES_ENABLED` | Enables GitHub Pages publication |
| `ECHO_PAGES_LOCAL_BACKEND` | Enables local-backend demonstration mode |
| `ECHO_PUBLIC_API_URL` | Backend endpoint |
| `ECHO_PUBLIC_WS_URL` | WebSocket signaling endpoint |

For the local-backend configuration:

```env
ECHO_PAGES_ENABLED=true
ECHO_PAGES_LOCAL_BACKEND=1
ECHO_PUBLIC_API_URL=http://localhost:8080
ECHO_PUBLIC_WS_URL=ws://localhost:8080/ws/signaling
```

The Pages-specific Compose configuration extends the allowed
client origins and applies dedicated session-cookie settings.

Additional configuration and browser compatibility details are
documented in [`infra/README-pages.md`](infra/README-pages.md).

---

## 📱 Native Builds

The Expo application supports Android and iOS through EAS Build.

Build profiles are defined in:

```text
frontend/eas.json
```

| Profile | Distribution | Target |
|---|---|---|
| `development` | Internal | Android APK / iOS Simulator |
| `preview` | Internal | Android APK / iOS |

Frontend environment configuration:

```env
EXPO_PUBLIC_API_URL=
EXPO_PUBLIC_WS_URL=
EXPO_PUBLIC_BASE_PATH=
EXPO_PUBLIC_LOCAL_HTTP=0
```

API, signaling and TURN endpoints must be configured according
to the target network environment. The default loopback-only
Docker deployment is intended for same-machine execution.

Native builds require a custom Expo development client due to
the WebRTC native dependencies.

---

## 🚧 Project Scope and Limitations

E.C.H.O. is an academic prototype designed for controlled
demonstration and software verification.

- Digital identity, parental authorization, partner verification,
  emergency services and geolocation are implemented through
  simulated external services.
- SAP abuse prevention operates at installation level rather
  than through physical device identification.
- The default deployment uses loopback-bound services and
  synthetic user identities.
- Real institutional integrations, public service deployment
  and clinical validation are outside the project scope.

---

## 👥 Credits

E.C.H.O. was designed and developed by our team, **C20 - Cas8**,
as part of the *Software Project Management (Gestione dei Progetti Software)* course.
