# TC_3.3

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.2.1, pp. 17.

- Test item: [TI_3](../test-items.md).
- Use case: `UC_GU`.
- Test frame: `RU4`, `NA1`.
- Category Partition: [authorizations](../../tp/category-partition/authorizations.md).

## Preconditions

An authenticated Supervisor has opened a Helper profile. Authorizations A and B are configurable; B is assigned. Training documentation justifies assigning A and removing B.

## Event flow

1. The Supervisor selects “Modifica abilitazioni” from the Helper profile
2. The system shows configurable authorizations
3. the Supervisor selects A and deselects B based on training documentation
4. The Supervisor confirms the change and reopens the profile to verify persisted authorizations

## Inputs

| Input | Value |
|---|---|
| nome | TestGiven06 |
| cognome | TestFamily03 |
| dataNascita | 01/01/2004 |
| ruolo | Helper |
| abilitazione da assegnare | A |
| abilitazione da rimuovere | B |

## Oracle

The Helper profile contains A and B is removed. Changes persist on reopening. The Supervisor receives confirmation and the Helper receives an update notification.
