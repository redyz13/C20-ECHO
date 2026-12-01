# DPD — State

Source: `C20_E.C.H.O._DPD.pdf`, v1.0.0 (2026-11-28), §1.2, pp. 7–8.

## Required application

Apply State to `RichiestaAscolto`, encapsulating state-dependent behavior in dedicated state classes. The context delegates events to its current state; the abstract state rejects events by default unless the concrete state permits them. Preserve the request lifecycle and guards defined by RAD SCD1, the Safe Access Path feedback exemption and the prohibition on voluntary session closure during Safe Escalation. Do not scatter state transition conditionals across application controls.

## Participants

The identifiers below identify the source design roles. The UML example on p. 8 illustrates the pattern; it is not a mandatory literal class or method signature specification.

- `RichiestaAscolto` (Context): holds the current state, delegates events to it and exposes its name (`getStato()` in the source).
- `StatoRichiesta` (abstract State): declares a method for each statechart event; rejects unsupported events by default.

## Concrete states and permitted events

| Source state class | State | Event / condition | Result |
|---|---|---|---|
| `StatoCreata` | Creata | Valid request submission | In attesa |
| `StatoInAttesa` | In attesa | No Helper in the group accepts; other Helpers available | Remain In attesa; initiate new matching |
| `StatoInAttesa` | In attesa | No Helper accepts; no other Helpers available | Non assegnata |
| `StatoInAttesa` | In attesa | Helper accepts | In corso |
| `StatoInAttesa` | In attesa | Caller cancels | Annullata |
| `StatoInAttesa` | In attesa | Overall timeout expires | Non assegnata |
| `StatoInAttesa` | In attesa | Reconnection timeout expires | Annullata |
| `StatoInCorso` | In corso | Session ends or reconnection timeout expires; ordinary session | In attesa di feedback |
| `StatoInCorso` | In corso | Session ends or reconnection timeout expires; SAP session | Terminata |
| `StatoInAttesaDiFeedback` | In attesa di feedback | Feedback submitted | Terminata |
| `StatoTerminata` | Terminata | Any further event | Reject |
| `StatoNonAssegnata` | Non assegnata | Any further event | Reject |
| `StatoAnnullata` | Annullata | Any further event | Reject |

Voluntary session closure is forbidden while Safe Escalation is in progress. Reject invalid transitions (including cancellation after acceptance and duplicate feedback). The DPD does not specify timeout durations; apply the applicable requirements and documented dispositions.

## Related specifications

- [UML example](diagrams/state.puml) and [known issues](known-issues.md).

- [RAD SCD1](../../requirements/rad/diagrams/statechart/SCD1.puml): request lifecycle.
- [RAD communication requirements](../../requirements/rad/functional/RF_GC.md): `RF_GC_3`.
- [RAD known issues](../../requirements/rad/known-issues.md): `KI_RAD_01`, `KI_RAD_02`.
- [SDD Class Diagram](../sdd/diagrams/class-diagram.puml): `RichiestaAscolto`.
- [Requests](../sdd/subsystems/IRichieste.md), [Matching](../sdd/subsystems/IMatching.md), [Communication](../sdd/subsystems/IComunicazione.md), [Feedback](../sdd/subsystems/IFeedback.md), [Safe Escalation](../sdd/subsystems/ISafeEscalation.md).

The required pattern does not preclude additional justified design patterns consistent with the baseline.
