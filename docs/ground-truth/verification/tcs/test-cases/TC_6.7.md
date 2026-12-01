# TC_6.7

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.5.1, pp. 32–33.

- Test item: [TI_6](../test-items.md).
- Use case: `UC_GSE`.
- Test frame: `SC2`, `EAS1`, `RTE1`, `LAI2`, `LMO1`.
- Category Partition: [safe-escalation](../../tp/category-partition/safe-escalation.md).

## Preconditions

An active Caller–Helper listening session exists. Fallback is active (no Supervisor available or confirmation timeout expired).

## Event flow

1. The Helper manages escalation in fallback mode by continuing listening without activating emergency services
2. At the end of fallback the Helper attempts to submit the form with `azioniIntraprese` completed and `motivazioni` empty

## Inputs

| Input | Value |
|---|---|
| statoConnessione | attiva |
| esitoAssegnazioneSupervisor | fallback |
| richiestaTrasferimentoEsterno | false |
| azioniIntraprese | “Mantenimento del contatto con il Caller e forniti i riferimenti a servizi esterni” |
| motivazioni | null |

## Oracle

Report saving fails because mandatory `motivazioni` is missing. The system displays an error and requires form completion before closing reporting.
