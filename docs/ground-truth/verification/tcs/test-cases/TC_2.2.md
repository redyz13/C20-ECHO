# TC_2.2

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.1.2, pp. 10.

- Test item: [TI_2](../test-items.md).
- Use case: `UC_ACM`.
- Test frame: `VDN1`.
- Category Partition: [minor-access](../../tp/category-partition/minor-access.md).

## Preconditions

The user is on the authentication screen.

## Event flow

1. The Caller declares being a minor in the age questionnaire and selects SPID/CIE authentication
2. The system starts authentication with the provider
3. The SPID/CIE mock returns a positive result
4. the system detects an age below 14 from the returned data
5. The system blocks registration

## Inputs

| Input | Value |
|---|---|
| esitoAutenticazione | true |
| nome | TestGiven04 |
| cognome | TestFamily04 |
| dataNascita | 15/05/2015 (reference 30/11/2026) |

## Oracle

Registration is prevented because the Caller is under 14; alternative informational resources are presented.
