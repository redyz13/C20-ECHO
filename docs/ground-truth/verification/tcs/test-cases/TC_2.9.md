# TC_2.9

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.1.2, pp. 15.

- Test item: [TI_2](../test-items.md).
- Use case: `UC_ACM`.
- Test frame: `VDN3`, `EA2`, `SA2`, `MO1`.
- Category Partition: [minor-access](../../tp/category-partition/minor-access.md).

## Preconditions

The Caller is on the authentication screen. The identity returned by the SPID/CIE mock is associated with an existing account.

## Event flow

1. The Caller declares being a minor in the age questionnaire and selects SPID/CIE authentication
2. The system starts authentication with the provider
3. The mock returns successful authentication
4. the system verifies valid parental authorization and checks if the identity is registered
5. The system verifies an age of 14–17
6. The system opens an ordinary session for the existing account
7. The system communicates success and completes access

## Inputs

| Input | Value |
|---|---|
| esitoAutenticazione | true (valid parental authorization) |
| nome | TestGiven03 |
| cognome | TestFamily03 |
| dataNascita | 10/06/2010 (reference 30/11/2026) |
| statoAccount | utenteRegistrato |
| modalitaOspite | false |

## Oracle

The Caller accesses their personal area pseudonymously using the existing account. No new account is created.
