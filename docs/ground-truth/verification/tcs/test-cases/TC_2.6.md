# TC_2.6

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.1.2, pp. 13.

- Test item: [TI_2](../test-items.md).
- Use case: `UC_ACM`.
- Test frame: `VDN3`, `EA4`, `DI1`, `NAS1`.
- Category Partition: [minor-access](../../tp/category-partition/minor-access.md).

## Preconditions

The user is on the authentication screen. The device is not inhibited but has reached the maximum permitted SAP accesses in the configured time window.

## Event flow

1. The Caller declares being 16, indicates difficulty involving parents and selects Safe Access Path
2. The system detects that the device is not inhibited and its usage count has reached the configured limit
3. The system blocks SAP access and communicates the negative result

## Inputs

| Input | Value |
|---|---|
| esitoAutenticazione | not applicable (Safe Access Path) |
| idDispositivo | 2 |
| inibito | false |
| numeroAccessiSAP | equal to the configured threshold for the time window |

## Oracle

SAP access is blocked and the Caller is informed that they cannot proceed.
