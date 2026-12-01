# TC_1.1

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.1.1, pp. 6–7.

- Test item: [TI_1](../test-items.md).
- Use case: `UC_AO`.
- Test frame: `EA1`.
- Category Partition: [authentication](../../tp/category-partition/authentication.md).

## Preconditions

The user is on the authentication screen.

## Event flow

1. The user answers the age questionnaire and selects SPID/CIE authentication
2. The system starts authentication with the provider
3. The provider returns a negative result
4. The system communicates the authentication result

## Inputs

| Input | Value |
|---|---|
| esitoAutenticazione | false |
| dataNascita | null |
| statoAccount | null |

## Oracle

Access is denied and a SPID/CIE authentication message is displayed. Authenticated-only features remain inaccessible and no registration is started.
