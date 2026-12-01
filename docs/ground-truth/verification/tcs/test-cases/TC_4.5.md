# TC_4.5

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.3.1, pp. 23–24.

- Test item: [TI_4](../test-items.md).
- Use case: `UC_GAI`.
- Test frame: `SRA2`, `NC2`, `LD2`, `FCD2`, `SCR1`.
- Category Partition: [request-and-matching](../../tp/category-partition/request-and-matching.md).

## Preconditions

The Caller is authenticated, has no active listening requests and is on the request form. Start the test before the overall request deadline and verify the outcome at 10:00 on 30/11/2026.

## Event flow

1. There are no active listening requests for the Caller
2. The Caller fills the form with valid categories, description and channel
3. The Caller selects “Invia richiesta”
4. The first group does not accept (one Helper refuses; the others do not answer before the proposal deadline). The system withdraws proposals and contacts a second group excluding previously contacted Helpers.
5. The second group does not accept and the overall request timeout is reached.

## Inputs

| Input | Value |
|---|---|
| stato | Null |
| categorie | [“Ansia”, “Solitudine”] |
| descrizione | “Ho bisogno di parlare con qualcuno.” |
| canaleDesiderato | chat |
| termine complessivo di attesa (orologio di test) | 30/11/2026 09:50 |

## Oracle

At the overall request timeout no Helper is assigned; the request becomes `Non Assegnata` and the Caller is informed that no Helper is available, with the specified alternatives.
