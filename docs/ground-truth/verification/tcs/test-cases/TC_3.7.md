# TC_3.7

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.2.1, pp. 19–20.

- Test item: [TI_3](../test-items.md).
- Use case: `UC_GU`.
- Test frame: `RU3`, `CEP1`.
- Category Partition: [authorizations](../../tp/category-partition/authorizations.md).

## Preconditions

The user has completed SPID/CIE authentication and requests access as Supervisor.

## Event flow

1. Start Supervisor authorization verification
2. The system receives the target user data and checks `codiceEntePartner`
3. The system detects that the Partner Entity code is missing

## Inputs

| Input | Value |
|---|---|
| codiceEntePartner | null |
| nome | TestGiven05 |
| cognome | TestFamily07 |
| dataNascita | 01/01/2002 |
| ruolo | Supervisor |

## Oracle

Supervisor access is denied because the Partner Entity code is missing. The system displays the error without querying the external interface.
