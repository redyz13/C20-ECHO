# TC_6.5

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.5.1, pp. 31.

- Test item: [TI_6](../test-items.md).
- Use case: `UC_GSE`.
- Test frame: `SC2`, `EAS2`, `RTE2`, `ESE3`.
- Category Partition: [safe-escalation](../../tp/category-partition/safe-escalation.md).

## Preconditions

An active listening session exists between an authenticated Caller with valid minimum data and a Helper. The Supervisor has taken over Safe Escalation and the simulated emergency-service interface is reachable.

## Event flow

1. The Supervisor starts transfer of responsibility to emergency services
2. The system transmits only strictly necessary essential data to the simulated external service, which confirms takeover

## Inputs

| Input | Value |
|---|---|
| statoConnessione | attiva |
| esitoAssegnazioneSupervisor | assegnatoConfermato |
| richiestaTrasferimentoEsterno | true |
| esitoServiziEmergenza | presaInCaricoConfermata |

## Oracle

Only essential Caller data are transmitted and takeover is confirmed. The Caller–Helper channel stays active until takeover, no conversation content is saved and 10 seconds after the procedure concludes, the system records the outcome in audit logs.
