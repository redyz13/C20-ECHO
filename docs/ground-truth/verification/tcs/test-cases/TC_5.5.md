# TC_5.5

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.4.1, pp. 27–28.

- Test item: [TI_5](../test-items.md).
- Use case: `UC_CS`.
- Test frame: `SC2`, `MO2`, `FLA2`, `FDV2`.
- Category Partition: [session-closure-feedback](../../tp/category-partition/session-closure-feedback.md).

## Preconditions

The Caller is authenticated and is on the listening session screen.

## Event flow

1. Caller and Helper take turns speaking during an audio call and both verify that they can hear each other
2. The Caller selects “Termina sessione”
3. The Caller confirms session closure
4. The Caller fills the feedback form with the specified inputs
5. The Caller selects “Invia feedback”

## Inputs

| Input | Value |
|---|---|
| statoConnessione | attiva |
| modalitaOspite | false |
| livelloAffinita | 4 |
| disconnessioneVolontaria | false |

## Oracle

The audio call works in both directions. The system closes the session, records anonymous feedback without a report, retains no communication content and changes the request to `Terminata`.
