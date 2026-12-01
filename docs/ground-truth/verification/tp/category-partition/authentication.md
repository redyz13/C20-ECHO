# TP — Autenticazione utente

Source: `C20_E.C.H.O._TP.pdf`, v1.0.0 (2026-11-28), §10.1.1, pp. 10.

Category and choice identifiers are local to this test area. Constraints and properties retain the source notation. See [Test Plan](../test-plan.md) for the applicable testing obligations.

## Categories and choices

| Parameter / condition | Category | Choice | Definition |
|---|---|---|---|
| `esitoAutenticazione` (boolean) | Valore [EA] | `EA1` | `autenticazioneNegata = false` [error] (invalid credentials or cancellation at the SPID/CIE provider) |
| `esitoAutenticazione` (boolean) | Valore [EA] | `EA2` | `autenticazioneConcessa = true` [PROPERTY EA_OK] |
| `dataNascita` | Validità [VDN] | `VDN1` | Age < 14 [if EA_OK] |
| `dataNascita` | Validità [VDN] | `VDN2` | 14 ≤ age ≤ 17 [if EA_OK] (see §10.1.2) |
| `dataNascita` | Validità [VDN] | `VDN3` | Age ≥ 18 [if EA_OK] [PROPERTY VDN_OK] |
| `statoAccount` (`AccountUtente`) | Valore [SA] | `SA1` | `nuovoUtente` (first access with registration and acquisition of personal data, RF_GA_1) [if VDN_OK] |
| `statoAccount` (`AccountUtente`) | Valore [SA] | `SA2` | `utenteRegistrato` (ordinary access to an existing account, RF_GA_4) [if VDN_OK] |

## Selected test frames

| Test Case ID | Test frame | Expected outcome (TP) |
|---|---|---|
| `TC_1.1` | `EA1` | SPID/CIE authentication denied or cancelled. |

The TP table contains only TC_1.1. TC_1.2–TC_1.4 are specified in TCS and remain mandatory; use their TCS frame specifications.
