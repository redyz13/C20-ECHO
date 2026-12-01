# TP — Chiusura sessione e feedback obbligatorio

Source: `C20_E.C.H.O._TP.pdf`, v1.0.0 (2026-11-28), §10.4.1, pp. 17–18.

Category and choice identifiers are local to this test area. Constraints and properties retain the source notation. See [Test Plan](../test-plan.md) for the applicable testing obligations.

## Categories and choices

| Parameter / condition | Category | Choice | Definition |
|---|---|---|---|
| `statoConnessione` (`SessioneAscolto`; attiva / non_attiva) | Valore [SC] | `SC1` | `statoConnessione ≠ attiva` (false) [error] |
| `statoConnessione` (`SessioneAscolto`; attiva / non_attiva) | Valore [SC] | `SC2` | `statoConnessione = attiva` (true) [PROPERTY SC_OK] |
| `modalitaOspite` (`SessioneUtente`, boolean) | Valore [MO] | `MO1` | `modalitaOspite = true` [if SC_OK] [PROPERTY MO_SAP] |
| `modalitaOspite` (`SessioneUtente`, boolean) | Valore [MO] | `MO2` | `modalitaOspite = false` [if SC_OK] [PROPERTY MO_OK] |
| `livelloAffinita` (`Feedback`, 1–5) | Formato [FLA] | `FLA1` | Value missing OR outside scale [if MO_OK] |
| `livelloAffinita` (`Feedback`, 1–5) | Formato [FLA] | `FLA2` | Format valid (true) [if MO_OK] [PROPERTY FLA_OK] |
| `disconnessioneVolontaria` (`Feedback`, boolean) | Formato [FDV] | `FDV1` | Report present (true) [if FLA_OK] |
| `disconnessioneVolontaria` (`Feedback`, boolean) | Formato [FDV] | `FDV2` | Report absent (false) [if FLA_OK] |

## Selected test frames

| Test Case ID | Test frame | Expected outcome (TP) |
|---|---|---|
| `TC_5.1` | `SC1` | Invalid: listening session inactive. |
| `TC_5.2` | `SC2, MO1` | Valid: session closed without requesting feedback (Safe Access Path). |
| `TC_5.3` | `SC2, MO2, FLA1` | Invalid: affinity level not selected or invalid. |
| `TC_5.4` | `SC2, MO2, FLA2, FDV1` | Valid: feedback with report and alert to Supervisors when threshold is reached. |
| `TC_5.5` | `SC2, MO2, FLA2, FDV2` | Valid: session closed and anonymous feedback recorded without report. |
