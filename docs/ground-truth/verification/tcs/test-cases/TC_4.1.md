# TC_4.1

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.3.1, pp. 21–22.

- Test item: [TI_4](../test-items.md).
- Use case: `UC_GAI`.
- Test frame: `SRA1`.
- Category Partition: [request-and-matching](../../tp/category-partition/request-and-matching.md).

## Preconditions

An authenticated Caller is on the main screen. An active listening request associated with the account has a state other than `Non assegnata`, `Annullata` or `Terminata`.

## Event flow

1. An existing listening request has state `in attesa`
2. The Caller selects “Richiedi ascolto”

## Inputs

| Input | Value |
|---|---|
| stato | in attesa |

## Oracle

The form is not shown and the Caller is informed that an active request already exists. No new request is created.
