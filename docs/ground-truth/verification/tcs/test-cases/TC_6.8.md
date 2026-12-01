# TC_6.8

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.5.1, pp. 33–34.

- Test item: [TI_6](../test-items.md).
- Use case: `UC_GSE`.
- Test frame: `SC2`, `EAS1`, `RTE1`, `LAI2`, `LMO2`.
- Category Partition: [safe-escalation](../../tp/category-partition/safe-escalation.md).

## Preconditions

An active Caller–Helper listening session exists. No Supervisor is available or all available Supervisors exceed the confirmation timeout. The system activates fallback with a non-blocking notification to the Helper.

## Event flow

1. The Helper manages escalation by continuing listening and orienting the Caller, keeping the channel active
2. At the end of fallback the Helper correctly completes all mandatory report fields and saves the report

## Inputs

| Input | Value |
|---|---|
| statoConnessione | attiva |
| esitoAssegnazioneSupervisor | fallback |
| richiestaTrasferimentoEsterno | false |
| azioniIntraprese | “Mantenimento del contatto con il Caller e forniti i riferimenti a servizi esterni” |
| motivazioni | “Assenza di pericolo per l’incolumità del Caller” |

## Oracle

Fallback concludes correctly and the report is saved in the database with access restricted to authorized Supervisors. The Caller–Helper channel is not interrupted, conversation content is not saved and 10 seconds after conclusion the system records the outcome in audit logs.
