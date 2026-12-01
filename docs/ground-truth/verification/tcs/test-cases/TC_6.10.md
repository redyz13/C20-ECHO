# TC_6.10

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §2.5.1, pp. 35–36.

- Test item: [TI_6](../test-items.md).
- Use case: `UC_GSE`.
- Test frame: `SC2`, `EAS1`, `RTE2`, `ESE3`, `LAI2`, `LMO2`.
- Category Partition: [safe-escalation](../../tp/category-partition/safe-escalation.md).

## Preconditions

An active listening session exists between an authenticated Caller with valid minimum data and a Helper in fallback mode because no Supervisor is available. The simulated emergency-service interface is reachable.

## Event flow

1. The Helper directly activates urgent transfer to emergency services
2. The system transmits only essential Caller data and receives takeover confirmation from the simulated external service
3. The Helper completes all mandatory fallback report fields and saves the report

## Inputs

| Input | Value |
|---|---|
| statoConnessione | attiva |
| esitoAssegnazioneSupervisor | fallback |
| richiestaTrasferimentoEsterno | true |
| esitoServiziEmergenza | presaInCaricoConfermata |
| azioniIntraprese | “Attivato trasferimento urgente ai servizi di emergenza e mantenuto contatto continuo con il Caller fino alla presa in carico.” |
| motivazioni | “Situazione di pericolo rilevata durante la sessione in assenza di Supervisor disponibili.” |

## Oracle

Transfer is confirmed with only essential data. The channel stays active until takeover. The report is accessible only by authorized Supervisors. Ten seconds after closure the audit records the outcome without conversation content.
