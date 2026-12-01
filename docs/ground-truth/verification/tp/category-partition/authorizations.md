# TP — Verifica abilitazioni Helper e Supervisor

Source: `C20_E.C.H.O._TP.pdf`, v1.0.0 (2026-11-28), §10.2.1, pp. 13–15.

Category and choice identifiers are local to this test area. Constraints and properties retain the source notation. See [Test Plan](../test-plan.md) for the applicable testing obligations.

## Categories and choices

| Parameter / condition | Category | Choice | Definition |
|---|---|---|---|
| Role and operation | Valore [RU] | `RU1` | `ruolo = Caller` (requests access to Gestione Helper) [error] |
| Role and operation | Valore [RU] | `RU2` | `ruolo = Helper` (verification with partner entity) [PROPERTY RU_HELPER, RU_OK] |
| Role and operation | Valore [RU] | `RU3` | `ruolo = Supervisor` (requested role) [PROPERTY RU_SUPERVISOR, RU_OK] |
| Role and operation | Valore [RU] | `RU4` | `ruolo = Helper` (manual modification by Supervisor) [PROPERTY RU_MAN] |
| `codiceEntePartner` (`Abilitazione`, non-empty string) | Formato [CEP] | `CEP1` | Code absent (null or empty) [if RU_OK] |
| `codiceEntePartner` (`Abilitazione`, non-empty string) | Formato [CEP] | `CEP2` | Code present [if RU_OK] [PROPERTY CEP_OK] |
| Authorizations concerned (configurable in system) | Validità [NA] | `NA1` | Authorizations to select and deselect in Helper profile [if RU_MAN] |
| Authorizations concerned (configurable in system) | Validità [NA] | `NA2` | Authorization supported by system [if CEP_OK] [PROPERTY NA_OK] |
| `esitoVerificaEntePartner` (`IEntiPartner`; true / false / erroreComunicazione) | Valore [EVE] | `EVE1` | `erroreComunicazione` = timeout / external service unreachable [if NA_OK] |
| `esitoVerificaEntePartner` (`IEntiPartner`; true / false / erroreComunicazione) | Valore [EVE] | `EVE2` | `certificazioneNonValida = false` [if NA_OK] |
| `esitoVerificaEntePartner` (`IEntiPartner`; true / false / erroreComunicazione) | Valore [EVE] | `EVE3` | `certificazioneVerificata = true` [if NA_OK] [PROPERTY EVE_OK] |

## Selected test frames

| Test Case ID | Test frame | Expected outcome (TP) |
|---|---|---|
| `TC_3.1` | `RU1` | Invalid: role not eligible to manage/verify authorizations. |
| `TC_3.2` | `RU2, CEP1` | Invalid: partner entity code missing. |
| `TC_3.3` | `RU4, NA1` | Valid: Helper authorizations manually assigned and updated; confirmation to Supervisor and notification to Helper. |
| `TC_3.4` | `RU2, CEP2, NA2, EVE1` | Invalid: communication error or timeout with partner entity interface. |
| `TC_3.5` | `RU2, CEP2, NA2, EVE2` | Invalid: certification not verified or recognized by partner entity. |
| `TC_3.6` | `RU2, CEP2, NA2, EVE3` | Valid: Helper authorization verified with partner entity and registered as active. |
| `TC_3.7` | `RU3, CEP1` | Invalid: partner entity code missing for Supervisor access. |
| `TC_3.8` | `RU3, CEP2, NA2, EVE1` | Invalid: communication error or timeout with partner entity interface for Supervisor. |
| `TC_3.9` | `RU3, CEP2, NA2, EVE2` | Invalid: Supervisor certification not verified or recognized by partner entity. |
| `TC_3.10` | `RU3, CEP2, NA2, EVE3` | Valid: Supervisor authorization verified with partner entity and role access permitted. |
