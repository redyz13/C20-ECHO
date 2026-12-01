# TP — Attivazione e gestione della Safe Escalation

Source: `C20_E.C.H.O._TP.pdf`, v1.0.0 (2026-11-28), §10.5.1, pp. 18–21.

Category and choice identifiers are local to this test area. Constraints and properties retain the source notation. See [Test Plan](../test-plan.md) for the applicable testing obligations.

## Categories and choices

| Parameter / condition | Category | Choice | Definition |
|---|---|---|---|
| `statoConnessione` (`SessioneAscolto`; attiva / non_attiva) | Valore [SC] | `SC1` | `statoConnessione ≠ attiva` (false) [error] |
| `statoConnessione` (`SessioneAscolto`; attiva / non_attiva) | Valore [SC] | `SC2` | `statoConnessione = attiva` (true) [PROPERTY SC_OK] |
| `esitoAssegnazioneSupervisor` (`Supervisor` / `ProceduraEscalation`; assegnatoConfermato / fallback) | Valore [EAS] | `EAS1` | No Supervisor available OR confirmation timeout for all available Supervisors [if SC_OK] [PROPERTY FALLBACK, EAS_OK] |
| `esitoAssegnazioneSupervisor` (`Supervisor` / `ProceduraEscalation`; assegnatoConfermato / fallback) | Valore [EAS] | `EAS2` | At least one available Supervisor confirms taking charge within the specified interval [if SC_OK] [PROPERTY SUP_OK, EAS_OK] |
| `richiestaTrasferimentoEsterno` (`ProceduraEscalation`, boolean) | Valore [RTE] | `RTE1` | `richiestaTrasferimentoEsterno = false` (internal resolution or continued listening) [if EAS_OK] [PROPERTY NO_TRASF] |
| `richiestaTrasferimentoEsterno` (`ProceduraEscalation`, boolean) | Valore [RTE] | `RTE2` | `richiestaTrasferimentoEsterno = true` (transfer to emergency services) [if EAS_OK] [PROPERTY TRASF_REQ] |
| `esitoServiziEmergenza` (`IServiziEsterni` / `DatiEmergenza`; presaInCaricoConfermata / inAttesaConferma / erroreTrasmissione) | Valore [ESE] | `ESE1` | `erroreTrasmissione` = communication error or external service unreachable [if TRASF_REQ] |
| `esitoServiziEmergenza` (`IServiziEsterni` / `DatiEmergenza`; presaInCaricoConfermata / inAttesaConferma / erroreTrasmissione) | Valore [ESE] | `ESE2` | `inAttesaConferma` = essential data transmitted, confirmation not yet received [if TRASF_REQ] |
| `esitoServiziEmergenza` (`IServiziEsterni` / `DatiEmergenza`; presaInCaricoConfermata / inAttesaConferma / erroreTrasmissione) | Valore [ESE] | `ESE3` | `presaInCaricoConfermata` = essential data transmitted and taking charge confirmed [if TRASF_REQ] [PROPERTY ESE_OK] |
| `azioniIntraprese` (`Rendicontazione`, non-empty string) | Lunghezza [LAI] | `LAI1` | Empty field [if FALLBACK and (NO_TRASF or ESE_OK)] |
| `azioniIntraprese` (`Rendicontazione`, non-empty string) | Lunghezza [LAI] | `LAI2` | Completed field [if FALLBACK and (NO_TRASF or ESE_OK)] [PROPERTY LAI_OK] |
| `motivazioni` (`Rendicontazione`, non-empty string) | Lunghezza [LMO] | `LMO1` | Empty field [if LAI_OK] |
| `motivazioni` (`Rendicontazione`, non-empty string) | Lunghezza [LMO] | `LMO2` | Completed field [if LAI_OK] [PROPERTY LMO_OK] |

## Selected test frames

| Test Case ID | Test frame | Expected outcome (TP) |
|---|---|---|
| `TC_6.1` | `SC1` | Invalid: no active listening session. |
| `TC_6.2` | `SC2, EAS2, RTE1` | Valid: escalation taken in charge by Supervisor, closed without external transfer and recorded in audit logs. |
| `TC_6.3` | `SC2, EAS2, RTE2, ESE1` | Invalid: communication error with emergency services; procedure remains open. |
| `TC_6.4` | `SC2, EAS2, RTE2, ESE2` | Pending: essential data sent; procedure remains open until taking-charge confirmation. |
| `TC_6.5` | `SC2, EAS2, RTE2, ESE3` | Valid: essential data transmitted, taking charge confirmed by emergency services and audit log recorded. |
| `TC_6.6` | `SC2, EAS1, RTE1, LAI1` | Invalid: actions taken not entered in fallback reporting form. |
| `TC_6.7` | `SC2, EAS1, RTE1, LAI2, LMO1` | Invalid: reasons not entered in fallback reporting form. |
| `TC_6.8` | `SC2, EAS1, RTE1, LAI2, LMO2` | Valid: fallback handled by continuing listening, reporting recorded and audit log saved. |
| `TC_6.9` | `SC2, EAS1, RTE2, ESE1` | Invalid: communication error with emergency services during fallback; procedure remains open. |
| `TC_6.10` | `SC2, EAS1, RTE2, ESE3, LAI2, LMO2` | Valid: urgent fallback transfer confirmed by emergency services, reporting and audit log recorded. |
