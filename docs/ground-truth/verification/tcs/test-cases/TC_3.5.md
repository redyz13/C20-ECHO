# TC_3.5

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.2.1, pp. 18–19.

- Test item: [TI_3](../test-items.md).
- Use case: `UC_GU`.
- Test frame: `RU2`, `CEP2`, `NA2`, `EVE2`.
- Category Partition: [authorizations](../../tp/category-partition/authorizations.md).

## Preconditions

The Supervisor is authenticated and has selected a Helper with a valid entity code and authorization. The authorization is initially inactive.

## Event flow

1. The Supervisor starts verification
2. After successful validation of `codiceEntePartner`, the system queries the relevant Partner Entity interface
3. The Partner Entity interface detects that the authorization is not verified/recognized and returns the result

## Inputs

| Input | Value |
|---|---|
| esitoVerifica | false |

## Oracle

The authorization remains inactive. The Supervisor sees the negative result and the Helper is notified of ineligibility.
