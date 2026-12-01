# TC_6.6

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.5.1, pp. 31–32.

- Test item: [TI_6](../test-items.md).
- Use case: `UC_GSE`.
- Test frame: `SC2`, `EAS1`, `RTE1`, `LAI1`.
- Category Partition: [safe-escalation](../../tp/category-partition/safe-escalation.md).

## Preconditions

An active Caller–Helper listening session exists. No Supervisor is available or all available Supervisors exceed the confirmation timeout. Fallback is activated with a non-blocking notification to the Helper.

## Event flow

1. The Helper manages escalation in fallback mode by continuing listening without activating emergency services
2. At the end of fallback the Helper attempts to submit the report with `azioniIntraprese` empty

## Inputs

| Input | Value |
|---|---|
| statoConnessione | attiva |
| esitoAssegnazioneSupervisor | fallback |
| richiestaTrasferimentoEsterno | false |
| azioniIntraprese | null |
| motivazioni | “Il Caller si è calmato e non è stato necessario contattare i servizi esterni.” |

## Oracle

Report saving fails because mandatory `azioniIntraprese` is missing. The system displays an error and requires form completion before closing reporting.
