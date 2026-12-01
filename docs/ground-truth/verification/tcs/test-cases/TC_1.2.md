# TC_1.2

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.1.1, pp. 7.

- Test item: [TI_1](../test-items.md).
- Use case: `UC_AO`.
- Test frame: `EA2`, `VDN1`.
- Category Partition: [authentication](../../tp/category-partition/authentication.md).

## Preconditions

The user is on the authentication screen.

## Event flow

1. The user answers the age questionnaire and selects SPID/CIE authentication
2. The system starts authentication with the provider
3. The provider returns a positive result
4. The system obtains the date of birth and calculates age
5. The system detects an age below 14
6. The system communicates the result

## Inputs

| Input | Value |
|---|---|
| esitoAutenticazione | true |
| dataNascita | 01/01/2013 (age 13 at reference date 30/11/2026) |
| statoAccount | null |

## Oracle

Registration is prevented because the user is under 14 and alternative informational resources are indicated.
