# TC_4.3

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.3.1, pp. 22–23.

- Test item: [TI_4](../test-items.md).
- Use case: `UC_GAI`.
- Test frame: `SRA2`, `NC2`, `LD1`.
- Category Partition: [request-and-matching](../../tp/category-partition/request-and-matching.md).

## Preconditions

The Caller is authenticated, has no active listening requests and is on the request form.

## Event flow

1. There are no active listening requests for the Caller
2. The Caller selects valid thematic categories and attempts to enter 501 characters in the optional description (RAD p. 77)
3. The Caller selects “Invia richiesta”

## Inputs

| Input | Value |
|---|---|
| stato | Null |
| categorie | [“Ansia”, “Solitudine”] |
| descrizione | string of 501 “a” characters |

## Oracle

The system prevents submission of a 501-character description. No request is created with an over-limit description.
