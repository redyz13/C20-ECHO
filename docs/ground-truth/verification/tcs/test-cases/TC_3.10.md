# TC_3.10

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.2.1, pp. 21.

- Test item: [TI_3](../test-items.md).
- Use case: `UC_GU`.
- Test frame: `RU3`, `CEP2`, `NA2`, `EVE3`.
- Category Partition: [authorizations](../../tp/category-partition/authorizations.md).

## Preconditions

The user has completed SPID/CIE authentication and requests access as Supervisor. The entity code is present and the requested authorization is for Supervisor.

## Event flow

1. The system starts Supervisor authorization verification and queries the Partner Entity interface
2. The interface detects that the authorization is verified and returns the result

## Inputs

| Input | Value |
|---|---|
| esitoVerifica | true |

## Oracle

The system confirms that the Partner Entity has verified the authorization and grants Supervisor access.
