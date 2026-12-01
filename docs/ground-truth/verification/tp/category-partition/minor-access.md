# TP — Accesso Caller minorenne

Source: `C20_E.C.H.O._TP.pdf`, v1.0.0 (2026-11-28), §10.1.2, pp. 11–13.

Category and choice identifiers are local to this test area. Constraints and properties retain the source notation. See [Test Plan](../test-plan.md) for the applicable testing obligations.

## Categories and choices

| Parameter / condition | Category | Choice | Definition |
|---|---|---|---|
| Caller age group | Validità [VDN] | `VDN1` | Age < 14 verified via SPID/CIE [error] |
| Caller age group | Validità [VDN] | `VDN2` | Age ≥ 18 verified via SPID/CIE [error] |
| Caller age group | Validità [VDN] | `VDN3` | Age 14–17 [PROPERTY VDN_OK] |
| Access path and Identity Provider (`IAuth`) outcome | Valore [EA] | `EA1` | SPID/CIE denied after declaring age 14–17 [if VDN_OK] |
| Access path and Identity Provider (`IAuth`) outcome | Valore [EA] | `EA2` | SPID/CIE successful, age verified from provider data, parental consent granted [if VDN_OK] [PROPERTY EA_OK] |
| Access path and Identity Provider (`IAuth`) outcome | Valore [EA] | `EA3` | SPID/CIE successful, age verified from provider data, parental consent denied or expired [if VDN_OK] |
| Access path and Identity Provider (`IAuth`) outcome | Valore [EA] | `EA4` | Safe Access Path: age declared in questionnaire, without SPID/CIE verification [if VDN_OK] [PROPERTY SAP] |
| `statoAccount` (`AccountUtente`) | Valore [SA] | `SA1` | `nuovoUtente` (first access with registration and acquisition of personal data, RF_GA_1) [if EA_OK] |
| `statoAccount` (`AccountUtente`) | Valore [SA] | `SA2` | `utenteRegistrato` (ordinary access to existing account, RF_GA_4) [if EA_OK] |
| `inibito` (`Dispositivo`, boolean) | Valore [DI] | `DI1` | `inibito = false` [if SAP] [PROPERTY DI_OK] |
| `inibito` (`Dispositivo`, boolean) | Valore [DI] | `DI2` | `inibito = true` [if SAP] |
| `numeroAccessiSAP` (`Dispositivo`) | Validità [NAS] | `NAS1` | `numeroAccessiSAP ≥ sogliaMassima` [if DI_OK] |
| `numeroAccessiSAP` (`Dispositivo`) | Validità [NAS] | `NAS2` | `numeroAccessiSAP < sogliaMassima` [if DI_OK] [PROPERTY NAS_OK] |
| Expected session mode (`SessioneUtente`, boolean) | Valore [MO] | `MO1` | `modalitaOspite = false` (SPID/CIE access) [if EA_OK] |
| Expected session mode (`SessioneUtente`, boolean) | Valore [MO] | `MO2` | `modalitaOspite = true` (Safe Access Path access) [if NAS_OK] |

## Selected test frames

| Test Case ID | Test frame | Expected outcome (TP) |
|---|---|---|
| `TC_2.1` | `VDN3, EA3` | Invalid: parental authorization denied or expired. |
| `TC_2.2` | `VDN1` | Invalid: age below 14. |
| `TC_2.3` | `VDN2` | Invalid: access to the minor path at age 18 or above. |
| `TC_2.4` | `VDN3, EA2, SA1, MO1` | Valid: minor registration and access via SPID/CIE. |
| `TC_2.5` | `VDN3, EA4, DI2` | Invalid: device blocked from Safe Access Path. |
| `TC_2.6` | `VDN3, EA4, DI1, NAS1` | Invalid: Safe Access Path usage limit reached. |
| `TC_2.7` | `VDN3, EA4, DI1, NAS2, MO2` | Valid: guest access via Safe Access Path. |
| `TC_2.8` | `VDN3, EA1` | Invalid: SPID/CIE authentication denied. |
| `TC_2.9` | `VDN3, EA2, SA2, MO1` | Valid: authentication of an already registered minor Caller. |
