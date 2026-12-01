# TC_5.4

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.4.1, pp. 26–27.

- Test item: [TI_5](../test-items.md).
- Use case: `UC_CS`.
- Test frame: `SC2`, `MO2`, `FLA2`, `FDV1`.
- Category Partition: [session-closure-feedback](../../tp/category-partition/session-closure-feedback.md).

## Preconditions

The Caller is authenticated and is on the listening session screen. The Helper is one report below the configured alert threshold.

## Event flow

1. An active listening session exists between Caller and Helper
2. The Helper leaves before conclusion without agreement with the Caller
3. After the reconnection timeout the system closes the session and shows the feedback form
4. The Caller fills the feedback form with the specified inputs
5. The Caller selects “Invia feedback”

## Inputs

| Input | Value |
|---|---|
| statoConnessione | attiva |
| modalitaOspite | false |
| livelloAffinita | 4 |
| disconnessioneVolontaria | true |

## Oracle

Anonymous feedback and the report are recorded, the Helper counter is incremented and the request becomes `Terminata`. At the threshold, Supervisors are alerted with the Helper identifier and summary, without Caller identifying data or conversation content.
