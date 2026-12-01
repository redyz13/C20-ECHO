# DPD — Known Issues

Source: `C20_E.C.H.O._DPD.pdf`, v1.0.0.

| ID | References | Issue / disposition |
|---|---|---|
| KI_DPD_01 | §1.1, pp. 5–6; [Abstract Factory](abstract-factory.md), [UML example](diagrams/abstract-factory.puml), [IAccess](../sdd/subsystems/IAccess.md) | The illustrative `IAuth` interface shows authentication only, while the DPD text also requires parental authorization verification. Preserve both capabilities in the abstract product contract; the example signature is not exhaustive. |
| KI_DPD_02 | §1.2, p. 8; [State UML example](diagrams/state.puml), [SDD architecture](../sdd/architecture.md), [SDD architectural diagram](../sdd/diagrams/architecture.puml) | The example `GestioneRichiesteControl` holds a `RichiestaDiAiutoDAO` reference; the SDD specifies `GestioneRichiesteControl` → `RichiesteService` → `RichiestaDiAiutoDAO`. Preserve the SDD persistence boundary while applying State. |

## Cross-document clarifications

- The SDD class diagram models `RichiestaAscolto.stato` as `String`; the DPD refines its behavioral implementation through `StatoRichiesta` and concrete state classes. A stored or exposed state identifier does not replace State behavior. Preserve the defined lifecycle and persistence boundaries; the precise storage mapping is an implementation decision.
- DPD §1.2 explicitly includes the Safe Access Path feedback exemption and the prohibition on voluntary session closure during Safe Escalation. Apply these rules alongside RAD `RF_GC_3` and SDD §§3.6–3.7; see [RAD known issues](../../requirements/rad/known-issues.md), `KI_RAD_01` and `KI_RAD_02`. The DPD does not resolve the distinction between reconnection timeout and recovery time.

Escalate only unresolved material uncertainty. The UML examples remain illustrative; apply the prescribed patterns and all applicable RAD/SDD constraints.
