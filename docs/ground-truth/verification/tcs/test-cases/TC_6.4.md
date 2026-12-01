# TC_6.4

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.5.1, pp. 30–31.

- Test item: [TI_6](../test-items.md).
- Use case: `UC_GSE`.
- Test frame: `SC2`, `EAS2`, `RTE2`, `ESE2`.
- Category Partition: [safe-escalation](../../tp/category-partition/safe-escalation.md).

## Preconditions

The session is active and the Supervisor has taken over escalation. The emergency-service mock receives data but has not confirmed takeover.

## Event flow

1. The Supervisor requests transfer of responsibility to emergency services
2. The system transmits only strictly necessary data via `IServiziEsterni`
3. verify status before confirmation arrives

## Inputs

| Input | Value |
|---|---|
| statoConnessione | attiva |
| esitoAssegnazioneSupervisor | assegnatoConfermato |
| richiestaTrasferimentoEsterno | true |
| esitoServiziEmergenza | inAttesaConferma |

## Oracle

Transfer is awaiting confirmation. Escalation remains open and the Caller–Helper channel stays active.
