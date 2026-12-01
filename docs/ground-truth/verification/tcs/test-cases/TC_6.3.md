# TC_6.3

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.5.1, pp. 29–30.

- Test item: [TI_6](../test-items.md).
- Use case: `UC_GSE`.
- Test frame: `SC2`, `EAS2`, `RTE2`, `ESE1`.
- Category Partition: [safe-escalation](../../tp/category-partition/safe-escalation.md).

## Preconditions

An active Caller–Helper audio session exists. The Supervisor has confirmed Safe Escalation assignment. The simulated emergency-service interface returns a communication error/timeout.

## Event flow

1. The Supervisor starts transfer of responsibility to emergency services
2. The system attempts to transmit essential Caller data to `IServiziEsterni`

## Inputs

| Input | Value |
|---|---|
| statoConnessione | attiva |
| esitoAssegnazioneSupervisor | assegnatoConfermato |
| richiestaTrasferimentoEsterno | true |
| esitoServiziEmergenza | erroreTrasmissione |

## Oracle

Transfer is not completed due to the external communication error. The Supervisor is promptly notified, Safe Escalation remains open and the Caller–Helper communication channel stays active.
