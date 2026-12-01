# TC_6.1

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.5.1, pp. 28.

- Test item: [TI_6](../test-items.md).
- Use case: `UC_GSE`.
- Test frame: `SC1`.
- Category Partition: [safe-escalation](../../tp/category-partition/safe-escalation.md).

## Preconditions

The Helper is authenticated. The listening session with the Caller has ended and there is no active session.

## Event flow

1. An ended listening session exists with `statoConnessione != attiva`
2. Verify that the Safe Escalation command cannot start a procedure for the ended session

## Inputs

| Input | Value |
|---|---|
| statoConnessione | non_attiva |

## Oracle

No Safe Escalation procedure is started for the ended session.
