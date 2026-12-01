# TC_3.8

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.2.1, pp. 20.

- Test item: [TI_3](../test-items.md).
- Use case: `UC_GU`.
- Test frame: `RU3`, `CEP2`, `NA2`, `EVE1`.
- Category Partition: [authorizations](../../tp/category-partition/authorizations.md).

## Preconditions

The user has completed SPID/CIE authentication and requests access as Supervisor. The entity code is present and the requested authorization is for Supervisor. The mock simulates a timeout.

## Event flow

1. The system starts Supervisor authorization verification and queries the Partner Entity interface
2. The interface fails to respond in time or returns a communication error

## Inputs

| Input | Value |
|---|---|
| esitoVerifica | timeout |

## Oracle

Verification is interrupted by the timeout or communication error and cannot complete. Supervisor access is denied and the user is invited to retry later.
