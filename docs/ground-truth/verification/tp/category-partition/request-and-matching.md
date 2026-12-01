# TP — Richiesta di aiuto e matching

Source: `C20_E.C.H.O._TP.pdf`, v1.0.0 (2026-11-28), §10.3.1, pp. 15–17.

Category and choice identifiers are local to this test area. Constraints and properties retain the source notation. See [Test Plan](../test-plan.md) for the applicable testing obligations.

## Categories and choices

| Parameter / condition | Category | Choice | Definition |
|---|---|---|---|
| `stato` (`Richiesta Ascolto`) | Valore [SRA] | `SRA1` | Caller already has an active request (false) [error] |
| `stato` (`Richiesta Ascolto`) | Valore [SRA] | `SRA2` | Caller has no active requests (true) [PROPERTY SRA_OK] |
| `categorie` (`Richiesta Ascolto`) | Numero [NC] | `NC1` | Selected category count = 0 [if SRA_OK] |
| `categorie` (`Richiesta Ascolto`) | Numero [NC] | `NC2` | Selected category count ≥ 1 [if SRA_OK] [PROPERTY NC_OK] |
| `descrizione` (`Richiesta Ascolto`; limit from RAD p. 77) | Lunghezza [LD] | `LD1` | Length > 500 [if NC_OK] |
| `descrizione` (`Richiesta Ascolto`; limit from RAD p. 77) | Lunghezza [LD] | `LD2` | Length ≤ 500 (including empty; optional field) [if NC_OK] [PROPERTY LD_OK] |
| `canaleDesiderato` (`RichiestaAscolto`; chat / audio) | Formato [FCD] | `FCD1` | Channel other than chat or audio [if LD_OK] |
| `canaleDesiderato` (`RichiestaAscolto`; chat / audio) | Formato [FCD] | `FCD2` | Chat or audio channel [if LD_OK] [PROPERTY FCD_OK] |
| Matching outcome relative to total timeout | Validità [SCR] | `SCR1` | Total timeout reached without acceptance [if FCD_OK] |
| Matching outcome relative to total timeout | Validità [SCR] | `SCR2` | A Helper accepts before the proposal expires and within total timeout [if FCD_OK] [PROPERTY SCR_OK] |

## Selected test frames

| Test Case ID | Test frame | Expected outcome (TP) |
|---|---|---|
| `TC_4.1` | `SRA1` | Invalid: active request already exists. |
| `TC_4.2` | `SRA2, NC1` | Invalid: no category selected. |
| `TC_4.3` | `SRA2, NC2, LD1` | Invalid: description too long. |
| `TC_4.4` | `SRA2, NC2, LD2, FCD1` | Invalid: desired channel not valid. |
| `TC_4.5` | `SRA2, NC2, LD2, FCD2, SCR1` | Invalid: timeout without assignment. |
| `TC_4.6` | `SRA2, NC2, LD2, FCD2, SCR2` | Valid: request taken in charge and session started. |
