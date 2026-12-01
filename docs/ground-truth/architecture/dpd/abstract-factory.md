# DPD — Abstract Factory

Source: `C20_E.C.H.O._DPD.pdf`, v1.0.0 (2026-11-28), §1.1, pp. 5–6.

## Required application

Apply Abstract Factory to the four external service integrations. Application controls must depend on abstract products rather than instantiate concrete external service implementations directly. Select a single factory at application startup (e.g. through Spring configuration) and inject it into the consuming controls. Products used by the application must belong to the same family; do not mix simulated and real implementations.

The simulated family is required in the current implementation. The real family is an extension point outside the current implementation scope. Preserve replaceability without changes to business logic. Simulated services must support positive and negative outcomes, errors and timeouts for testing relevant use-case flows.

## Participants

The identifiers below identify the source design roles. The UML example on p. 6 illustrates the pattern; it is not a mandatory literal class or method signature specification.

| Role | Source identifier | Responsibility |
|---|---|---|
| Abstract Factory | `ServiziEsterniFactory` | Expose creation operations for all four abstract products. |
| Concrete Factory | `MockServiziEsterniFactory` | Create the simulated service family for development and testing. |
| Concrete Factory (future) | `ServiziEsterniRealiFactory` | Create the real service family. Outside current implementation scope. |

| Abstract product | Simulated product | Future real product | Responsibility |
|---|---|---|---|
| `IAuth` | `MockSpidCie` | `SpidCieClient` | SPID/CIE authentication and parental authorization verification. |
| `IEntiPartner` | `MockEntiPartner` | `EntiPartnerClient` | Verify Helper and Supervisor qualifications with the relevant partner organization. |
| `IServiziEsterni` | `MockServiziEmergenza` | `ServiziEmergenzaClient` | Transfer responsibility to emergency services, disclosing only strictly necessary data. |
| `IGeolocalizzazione` | `MockGeolocalizzazione` | `GeolocalizzazioneClient` | Obtain location when needed for emergency intervention. |

Clients: `GestioneAccessoControl`, `GestioneHelperControl`, `GestioneEscalationControl`. They consume the factory and use external services only through their interfaces.

## Related specifications

- [UML example](diagrams/abstract-factory.puml) and [known issues](known-issues.md).

- [SDD Architectural Diagram](../sdd/diagrams/architecture.puml): external service interfaces and consuming controls.
- [RAD non-functional requirements](../../requirements/rad/non-functional/requirements.md): `RNF_I_1`.
- [SDD design goals](../sdd/design-goals.md): `DG_5`.
- [Access](../sdd/subsystems/IAccess.md), [Helper](../sdd/subsystems/IHelper.md), [Safe Escalation](../sdd/subsystems/ISafeEscalation.md), [Fallback](../sdd/subsystems/IFallBack.md).
- [RAD Safe Escalation requirements](../../requirements/rad/functional/RF_SE.md): `RF_SE_2`, `RF_SE_3`, `RF_SE_5`; emergency service calls during fallback must use the same abstract service family. Preserve the SDD subsystem boundaries.

The required pattern does not preclude additional justified design patterns consistent with the baseline.
