# TC_2.1

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.1.2, pp. 9–10.

- Test item: [TI_2](../test-items.md).
- Use case: `UC_ACM`.
- Test frame: `VDN3`, `EA3`.
- Category Partition: [minor-access](../../tp/category-partition/minor-access.md).

## Preconditions

The Caller is on the authentication screen. The SPID/CIE mock is configured with a 16-year-old identity.

## Event flow

1. The Caller declares being a minor in the age questionnaire and selects SPID/CIE authentication
2. The system starts authentication with the provider
3. The mock returns successful authentication
4. the system checks the returned age and detects denial of parental authorization
5. The system communicates the result

## Inputs

| Input | Value |
|---|---|
| esitoAutenticazione | true (parental authorization denied) |
| nome | TestGiven03 |
| cognome | TestFamily03 |
| dataNascita | 10/06/2010 (reference 30/11/2026) |
| statoAccount | null |

## Oracle

Registration is blocked for lack of consent and the Caller is returned to the initial page.
