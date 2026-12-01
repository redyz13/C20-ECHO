# TC_2.7

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.1.2, pp. 13–14.

- Test item: [TI_2](../test-items.md).
- Use case: `UC_ACM`.
- Test frame: `VDN3`, `EA4`, `DI1`, `NAS2`, `MO2`.
- Category Partition: [minor-access](../../tp/category-partition/minor-access.md).

## Preconditions

The user is on the authentication screen. The device is not inhibited and its SAP access count within the configured time window is below the permitted maximum.

## Event flow

1. The Caller declares being 16, indicates difficulty involving parents and selects Safe Access Path
2. The system verifies that the device is not inhibited and usage is below the maximum
3. The system authorizes access, updates device `numeroAccessiSAP` and creates a guest-mode session
4. The system communicates success and completes access

## Inputs

| Input | Value |
|---|---|
| esitoAutenticazione | not applicable (Safe Access Path) |
| idDispositivo | 23 |
| inibito | false |
| numeroAccessiSAP | immediately below the configured threshold for the time window |
| modalitaOspite | true |

## Oracle

The Caller accesses as a guest through SAP. The system records one use for the current device.
