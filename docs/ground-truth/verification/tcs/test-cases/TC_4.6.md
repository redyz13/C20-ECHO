# TC_4.6

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.3.1, pp. 24–25.

- Test item: [TI_4](../test-items.md).
- Use case: `UC_GAI`.
- Test frame: `SRA2`, `NC2`, `LD2`, `FCD2`, `SCR2`.
- Category Partition: [request-and-matching](../../tp/category-partition/request-and-matching.md).

## Preconditions

The Caller is authenticated, has no active listening requests and is on the request form. Several eligible Helpers are available. The test clock is 10:00 on 30/11/2026.

## Event flow

1. There are no active listening requests for the Caller
2. The Caller fills the form with valid categories, description and channel
3. The Caller selects “Invia richiesta”
4. The system sends proposals to eligible Helpers
5. one Helper accepts first, before both the proposal deadline and overall timeout

## Inputs

| Input | Value |
|---|---|
| stato | Null |
| categorie | [“Ansia”, “Solitudine”] |
| descrizione | “Ho bisogno di parlare con qualcuno.” |
| canaleDesiderato | chat |
| termine complessivo di attesa (orologio di test) | 30/11/2026 10:10 |

## Oracle

The request becomes `In corso` with the first accepting Helper. Pending proposals are withdrawn, a pseudonymous session starts and the Caller is informed of the assignment.
