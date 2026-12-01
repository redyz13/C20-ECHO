# TC_3.2

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.2.1, pp. 16–17.

- Test item: [TI_3](../test-items.md).
- Use case: `UC_GU`.
- Test frame: `RU2`, `CEP1`.
- Category Partition: [authorizations](../../tp/category-partition/authorizations.md).

## Preconditions

A Supervisor has started an authorization verification for a Helper.

## Event flow

1. Start verification of a Helper authorization
2. The system receives the target user data and checks `codiceEntePartner`
3. The system detects that the Partner Entity code is missing

## Inputs

| Input | Value |
|---|---|
| codiceEntePartner | null |
| nome | TestGiven06 |
| cognome | TestFamily03 |
| dataNascita | 01/01/2004 |
| ruolo | Helper |

## Oracle

Helper authorizations remain unchanged. The Supervisor is informed that verification cannot be executed without the entity code.
