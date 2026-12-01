# TC_3.1

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.2.1, pp. 16.

- Test item: [TI_3](../test-items.md).
- Use case: `UC_GU`.
- Test frame: `RU1`.
- Category Partition: [authorizations](../../tp/category-partition/authorizations.md).

## Preconditions

An authenticated Caller attempts to access the Helper management section.

## Event flow

1. The Caller requests access to “Gestione Helper”
2. The system receives the requesting user data and checks the role
3. The system detects insufficient privileges and denies access

## Inputs

| Input | Value |
|---|---|
| ruolo | Caller |
| nome | TestGiven05 |
| cognome | TestFamily06 |
| dataNascita | 01/01/2004 |

## Oracle

The operation fails because the role is not authorized to manage or verify authorizations. Access is blocked, Helper authorizations remain unchanged and a privileges error is displayed.
