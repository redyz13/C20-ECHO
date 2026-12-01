# TC_4.4

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.3.1, pp. 23.

- Test item: [TI_4](../test-items.md).
- Use case: `UC_GAI`.
- Test frame: `SRA2`, `NC2`, `LD2`, `FCD1`.
- Category Partition: [request-and-matching](../../tp/category-partition/request-and-matching.md).

## Preconditions

The Caller is authenticated, has no active listening requests and is on the request form.

## Event flow

1. There are no active listening requests for the Caller
2. Submit valid categories and description to `IRichieste` with `video` as the desired channel
3. Verify the result

## Inputs

| Input | Value |
|---|---|
| stato | Null |
| categorie | [“Ansia”, “Solitudine”] |
| descrizione | “Ho bisogno di parlare con qualcuno.” |
| canaleDesiderato | video |

## Oracle

The video channel is rejected and the request is not created. Only chat and audio are allowed.
