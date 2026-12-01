# TC_2.4

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.1.2, pp. 11–12.

- Test item: [TI_2](../test-items.md).
- Use case: `UC_ACM`.
- Test frame: `VDN3`, `EA2`, `SA1`, `MO1`.
- Category Partition: [minor-access](../../tp/category-partition/minor-access.md).

## Preconditions

The Caller is on the authentication screen. The identity returned by the SPID/CIE mock has no existing account.

## Event flow

1. The Caller declares being a minor in the age questionnaire and selects SPID/CIE authentication
2. The system starts authentication with the provider
3. The mock returns successful authentication
4. the system verifies valid parental authorization and checks whether the identity is already registered
5. The system verifies an age of 14–17
6. The system registers the new Caller and opens an ordinary session
7. The system communicates success and completes access

## Inputs

| Input | Value |
|---|---|
| esitoAutenticazione | true (valid parental authorization) |
| nome | TestGiven03 |
| cognome | TestFamily03 |
| dataNascita | 10/06/2010 (reference 30/11/2026) |
| statoAccount | nuovoUtente |
| modalitaOspite | false |

## Oracle

The Caller is registered and accesses their personal area pseudonymously. Authorization does not grant parents access to requests or sessions.
