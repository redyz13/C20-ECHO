# TC_2.5

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.1.2, pp. 12.

- Test item: [TI_2](../test-items.md).
- Use case: `UC_ACM`.
- Test frame: `VDN3`, `EA4`, `DI2`.
- Category Partition: [minor-access](../../tp/category-partition/minor-access.md).

## Preconditions

The Helper reported improper use at the end of the previous Safe Access Path session. Access is attempted again from the same device.

## Event flow

1. The Caller declares being 16, indicates difficulty involving parents and selects Safe Access Path
2. The system checks device status, detects SAP inhibition and denies access
3. The system communicates the negative result

## Inputs

| Input | Value |
|---|---|
| esitoAutenticazione | not applicable (Safe Access Path) |
| idDispositivo | 3 |
| inibito | true |
| numeroAccessiSAP | not applicable (inhibited device) |

## Oracle

The report permanently inhibits the device from Safe Access Path. The new access is blocked and the Caller is informed.
