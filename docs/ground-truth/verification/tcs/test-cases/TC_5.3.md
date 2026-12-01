# TC_5.3

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.4.1, pp. 26.

- Test item: [TI_5](../test-items.md).
- Use case: `UC_CS`.
- Test frame: `SC2`, `MO2`, `FLA1`.
- Category Partition: [session-closure-feedback](../../tp/category-partition/session-closure-feedback.md).

## Preconditions

The Caller is authenticated and is on the listening session screen.

## Event flow

1. An active listening session exists between Caller and Helper
2. The Caller selects “Termina sessione”
3. The Caller confirms session closure
4. The Caller fills the feedback form with the specified inputs
5. The Caller selects “Invia feedback”

## Inputs

| Input | Value |
|---|---|
| statoConnessione | attiva |
| modalitaOspite | false |
| livelloAffinita | null |
| disconnessioneVolontaria | true |

## Oracle

Feedback is not recorded because the affinity level is missing. The Caller is informed that feedback is mandatory and the request remains `In attesa di feedback`.
