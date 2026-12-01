# TCS — Test items

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0 (2026-11-30), §1, pp. 5–6.

Test items group the six RAD use cases by the functional requirements and SDD subsystems involved. All 44 specified test cases are mandatory verification obligations, not an exhaustive test suite. Add justified coverage without changing baseline requirements or expected behavior. See [Test Plan](../tp/test-plan.md).

Associations below are at test-item level. They do not assert that every listed case verifies every listed requirement. Use the MT for individual requirement-to-test-case associations.

## TI_1 — Autenticazione utente

- Use case: [UC_AO](../../requirements/rad/use-cases/UC_AO.md).
- SDD subsystems: [IAccess](../../architecture/sdd/subsystems/IAccess.md).
- Functional requirements: `RF_GA_1`, `RF_GA_4`, `RF_GA_6` ([requirement definitions](../../requirements/rad/functional/RF_GA.md)).
- Test cases: `TC_1.1`, `TC_1.2`, `TC_1.3`, `TC_1.4`.

## TI_2 — Accesso Caller minorenne

- Use case: [UC_ACM](../../requirements/rad/use-cases/UC_ACM.md).
- SDD subsystems: [IAccess](../../architecture/sdd/subsystems/IAccess.md), [IProfili](../../architecture/sdd/subsystems/IProfili.md).
- Functional requirements: `RF_GA_1`, `RF_GA_2`, `RF_GA_3`, `RF_GA_4`, `RF_GA_6`, `RF_GA_8` ([requirement definitions](../../requirements/rad/functional/RF_GA.md)).
- Test cases: `TC_2.1`, `TC_2.2`, `TC_2.3`, `TC_2.4`, `TC_2.5`, `TC_2.6`, `TC_2.7`, `TC_2.8`, `TC_2.9`.

## TI_3 — Gestione abilitazioni Helper e verifica Supervisor

- Use case: [UC_GU](../../requirements/rad/use-cases/UC_GU.md) (Helper authorizations); Supervisor verification is referenced via `RF_GU_2`.
- SDD subsystems: [IHelper](../../architecture/sdd/subsystems/IHelper.md), [INotifiche](../../architecture/sdd/subsystems/INotifiche.md).
- Functional requirements: `RF_GU_1`, `RF_GU_2` ([requirement definitions](../../requirements/rad/functional/RF_GU.md)).
- Test cases: `TC_3.1`, `TC_3.2`, `TC_3.3`, `TC_3.4`, `TC_3.5`, `TC_3.6`, `TC_3.7`, `TC_3.8`, `TC_3.9`, `TC_3.10`.

## TI_4 — Richiesta di aiuto e matching

- Use case: [UC_GAI](../../requirements/rad/use-cases/UC_GAI.md).
- SDD subsystems: [IRichieste](../../architecture/sdd/subsystems/IRichieste.md), [IMatching](../../architecture/sdd/subsystems/IMatching.md).
- Functional requirements: `RF_GAI_1`, `RF_GAI_2`, `RF_GAI_3`, `RF_GAI_4`, `RF_GAI_5` ([requirement definitions](../../requirements/rad/functional/RF_GAI.md)).
- Test cases: `TC_4.1`, `TC_4.2`, `TC_4.3`, `TC_4.4`, `TC_4.5`, `TC_4.6`.

## TI_5 — Chiusura sessione e feedback obbligatorio

- Use case: [UC_CS](../../requirements/rad/use-cases/UC_CS.md).
- SDD subsystems: [IComunicazione](../../architecture/sdd/subsystems/IComunicazione.md), [IFeedback](../../architecture/sdd/subsystems/IFeedback.md).
- Functional requirements: `RF_GC_1`, `RF_GC_2`, `RF_GC_3`, `RF_GC_4`, `RF_GC_5` ([requirement definitions](../../requirements/rad/functional/RF_GC.md)).
- Test cases: `TC_5.1`, `TC_5.2`, `TC_5.3`, `TC_5.4`, `TC_5.5`.

## TI_6 — Attivazione e gestione della Safe Escalation

- Use case: [UC_GSE](../../requirements/rad/use-cases/UC_GSE.md).
- SDD subsystems: [ISafeEscalation](../../architecture/sdd/subsystems/ISafeEscalation.md), [IFallBack](../../architecture/sdd/subsystems/IFallBack.md), [INotifiche](../../architecture/sdd/subsystems/INotifiche.md).
- Functional requirements: `RF_SE_1`, `RF_SE_2`, `RF_SE_3`, `RF_SE_4`, `RF_SE_5`, `RF_SE_6` ([requirement definitions](../../requirements/rad/functional/RF_SE.md)).
- Test cases: `TC_6.1`, `TC_6.2`, `TC_6.3`, `TC_6.4`, `TC_6.5`, `TC_6.6`, `TC_6.7`, `TC_6.8`, `TC_6.9`, `TC_6.10`.
