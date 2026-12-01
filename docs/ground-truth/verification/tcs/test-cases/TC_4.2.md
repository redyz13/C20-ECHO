# TC_4.2

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.3.1, pp. 22.

- Test item: [TI_4](../test-items.md).
- Use case: `UC_GAI`.
- Test frame: `SRA2`, `NC1`.
- Category Partition: [request-and-matching](../../tp/category-partition/request-and-matching.md).

## Preconditions

The Caller is authenticated, has no active listening requests and is on the request form.

## Event flow

1. There are no active listening requests for the Caller
2. The Caller fills the form without selecting a thematic category
3. The Caller selects “Invia richiesta”

## Inputs

| Input | Value |
|---|---|
| stato | Null |
| categorie | Empty |

## Oracle

No request is created because no thematic category was selected. An error prompts the Caller to select at least one category.
