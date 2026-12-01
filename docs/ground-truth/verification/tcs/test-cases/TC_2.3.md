# TC_2.3

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.1.2, pp. 11.

- Test item: [TI_2](../test-items.md).
- Use case: `UC_ACM`.
- Test frame: `VDN2`.
- Category Partition: [minor-access](../../tp/category-partition/minor-access.md).

## Preconditions

The user is on the authentication screen.

## Event flow

1. The Caller declares being a minor in the age questionnaire and selects SPID/CIE authentication
2. The system starts authentication with the provider
3. The SPID/CIE mock returns a positive result
4. the system detects an age of at least 18, outside the minor-access age band
5. The system communicates the negative result

## Inputs

| Input | Value |
|---|---|
| esitoAutenticazione | true |
| nome | TestGiven05 |
| cognome | TestFamily05 |
| dataNascita | 20/02/2003 (reference 30/11/2026) |

## Oracle

Access through the minor Caller flow is denied because the user is an adult.
