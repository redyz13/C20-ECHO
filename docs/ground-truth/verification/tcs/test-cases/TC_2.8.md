# TC_2.8

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.1.2, pp. 14–15.

- Test item: [TI_2](../test-items.md).
- Use case: `UC_ACM`.
- Test frame: `VDN3`, `EA1`.
- Category Partition: [minor-access](../../tp/category-partition/minor-access.md).

## Preconditions

The Caller is on the authentication screen and declares being 16.

## Event flow

1. The Caller declares being a minor in the age questionnaire and selects SPID/CIE authentication
2. The system starts authentication with the provider
3. The mock rejects SPID/CIE credentials, returns no personal data, and parental authorization is not checked
4. The system communicates the result

## Inputs

| Input | Value |
|---|---|
| esitoAutenticazione | false |
| nome | null |
| cognome | null |
| dataNascita | null |
| statoAccount | null |

## Oracle

Authentication is interrupted, a SPID/CIE error is displayed and no session is opened.
