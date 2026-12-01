# TC_5.1

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.4.1, pp. 25.

- Test item: [TI_5](../test-items.md).
- Use case: `UC_CS`.
- Test frame: `SC1`.
- Category Partition: [session-closure-feedback](../../tp/category-partition/session-closure-feedback.md).

## Preconditions

The Caller is authenticated. The previous session has ended.

## Event flow

1. A listening session between Caller and Helper is already ended
2. The Caller repeats the closure request for the ended session

## Inputs

| Input | Value |
|---|---|
| statoConnessione | non_attiva |
| modalitaOspite | not applicable |

## Oracle

Closure fails because the listening session is not active.
