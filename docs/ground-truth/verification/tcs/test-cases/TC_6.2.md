# TC_6.2

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.5.1, pp. 29.

- Test item: [TI_6](../test-items.md).
- Use case: `UC_GSE`.
- Test frame: `SC2`, `EAS2`, `RTE1`.
- Category Partition: [safe-escalation](../../tp/category-partition/safe-escalation.md).

## Preconditions

An active Caller–Helper chat session has a stable connection. Two Supervisors are available. The first does not confirm in time; the second confirms.

## Event flow

1. The Helper selects “Safe Escalation” from the session screen
2. The system assigns the request to the first Supervisor and makes it visible within 30 seconds
3. after the confirmation timeout it reassigns it to the second Supervisor, who confirms in time
4. The Caller or Helper attempts to close the session while escalation is active
5. the second Supervisor then concludes escalation without transferring to emergency services

## Inputs

| Input | Value |
|---|---|
| statoConnessione | attiva |
| esitoAssegnazioneSupervisor | assegnatoConfermato |
| richiestaTrasferimentoEsterno | false |

## Oracle

Assignment is automatic with no refusal option. Reassignment occurs at confirmation timeout. Chat remains active and voluntary closure is blocked. Ordinary listening resumes after escalation. After 10 seconds, audit records date, time, actors and outcome, without chat content.
