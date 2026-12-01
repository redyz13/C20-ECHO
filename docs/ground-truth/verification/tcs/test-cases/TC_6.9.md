# TC_6.9

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.5.1, pp. 34–35.

- Test item: [TI_6](../test-items.md).
- Use case: `UC_GSE`.
- Test frame: `SC2`, `EAS1`, `RTE2`, `ESE1`.
- Category Partition: [safe-escalation](../../tp/category-partition/safe-escalation.md).

## Preconditions

An active Caller–Helper listening session exists. Fallback is active because no Supervisor is available. The simulated emergency-service interface is unreachable or returns a communication error.

## Event flow

1. On detecting urgency without a Supervisor, the Helper directly activates transfer to emergency services
2. The system attempts to transmit essential data to `IServiziEsterni`, which returns a transmission error

## Inputs

| Input | Value |
|---|---|
| statoConnessione | attiva |
| esitoAssegnazioneSupervisor | fallback |
| richiestaTrasferimentoEsterno | true |
| esitoServiziEmergenza | erroreTrasmissione |

## Oracle

Direct activation of emergency services fails because of a communication error. The Helper is notified immediately, Safe Escalation remains open in fallback and the Caller communication channel stays active.
