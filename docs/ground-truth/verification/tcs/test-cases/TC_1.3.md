# TC_1.3

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.1.1, pp. 7–8.

- Test item: [TI_1](../test-items.md).
- Use case: `UC_AO`.
- Test frame: `EA2`, `VDN3`, `SA1`.
- Category Partition: [authentication](../../tp/category-partition/authentication.md).

## Preconditions

The user is on the authentication screen.

## Event flow

1. The user answers the age questionnaire and selects SPID/CIE authentication
2. The system starts authentication with the provider
3. The provider returns a positive result
4. The system obtains the date of birth and calculates age
5. The system detects an adult user
6. The system verifies that the authenticated identity has no existing registered user
7. The system registers the user using the supplied data
8. The system communicates the result and grants access

## Inputs

| Input | Value |
|---|---|
| esitoAutenticazione | true |
| nome | TestGiven01 |
| cognome | TestFamily01 |
| dataNascita | 01/01/2002 |
| statoAccount | nuovoUtente |

## Oracle

The adult is recognized as unregistered. Registration completes and a new `Utente` with `idUtente`, `nome`, `cognome` and `dataNascita` is created. The system confirms registration and grants access.
