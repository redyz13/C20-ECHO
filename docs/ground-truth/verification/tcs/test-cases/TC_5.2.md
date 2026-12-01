# TC_5.2

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.4.1, pp. 25–26.

- Test item: [TI_5](../test-items.md).
- Use case: `UC_CS`.
- Test frame: `SC2`, `MO1`.
- Category Partition: [session-closure-feedback](../../tp/category-partition/session-closure-feedback.md).

## Preconditions

The Caller entered through Safe Access Path and is on an active session screen.

## Event flow

1. Caller and Helper exchange a chat message and both verify reception of the other participant’s message
2. The Caller selects “Termina sessione”
3. The Caller confirms session closure

## Inputs

| Input | Value |
|---|---|
| statoConnessione | attiva |
| modalitaOspite | true |

## Oracle

Messages are delivered during the session. On closure the request immediately becomes `Terminata` and the Caller returns to the main screen without feedback.
