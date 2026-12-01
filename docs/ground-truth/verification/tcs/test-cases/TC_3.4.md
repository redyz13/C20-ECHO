# TC_3.4

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.2.1, pp. 18.

- Test item: [TI_3](../test-items.md).
- Use case: `UC_GU`.
- Test frame: `RU2`, `CEP2`, `NA2`, `EVE1`.
- Category Partition: [authorizations](../../tp/category-partition/authorizations.md).

## Preconditions

The Supervisor is authenticated and has selected a Helper with a valid entity code and authorization. The Partner Entity mock is configured to simulate a timeout.

## Event flow

1. The Supervisor starts verification
2. After successful validation of `codiceEntePartner`, the system queries the relevant Partner Entity interface
3. The interface fails to respond within the predefined time or returns a communication error

## Inputs

| Input | Value |
|---|---|
| esitoVerifica | timeout |

## Oracle

Verification is interrupted by the timeout or communication error and cannot complete. The operation fails, the Helper profile remains unchanged and the Supervisor is notified of the technical error.
