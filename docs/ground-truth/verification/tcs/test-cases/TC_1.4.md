# TC_1.4

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.1.1, pp. 8–9.

- Test item: [TI_1](../test-items.md).
- Use case: `UC_AO`.
- Test frame: `EA2`, `VDN3`, `SA2`.
- Category Partition: [authentication](../../tp/category-partition/authentication.md).

## Preconditions

The user is on the authentication screen.

## Event flow

1. The user answers the age questionnaire and selects SPID/CIE authentication
2. The system starts authentication with the provider
3. The provider returns a positive result
4. The system obtains the date of birth and calculates age
5. The system detects an adult user
6. The system finds an existing registered user in persistent data
7. The system grants access and communicates the authentication result

## Inputs

| Input | Value |
|---|---|
| esitoAutenticazione | true |
| nome | TestGiven02 |
| cognome | TestFamily02 |
| dataNascita | 01/01/2004 |
| statoAccount | utenteRegistrato |

## Oracle

The adult is recognized as already registered. Authentication succeeds without starting registration or creating another `Utente`. The existing `idUtente` is retained and access is granted.
