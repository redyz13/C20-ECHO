# TCS — Known Issues

Source: `C20_E.C.H.O._TCS.pdf`, v1.0.0.

| ID | References | Issue / disposition |
|---|---|---|
| KI_TCS_01 | TC_1.2, TC_2.1–TC_2.4, TC_2.9; TC_4.5–TC_4.6 | Fixed birth dates and dated matching fixtures are time-dependent. Use a controlled test clock consistent with the stated age groups and deadline relationships (reference date 2026-11-30 for age fixtures where necessary). Do not hard-code the reference date or fixture-specific deadlines into production logic. |
| KI_TCS_02 | TC_2.8; TP §10.1.2; UC_ACM | Frame VDN3 describes the minor age band, but EA1 returns no identity data. Treat the age as declared for this denial fixture, not provider-verified; do not evaluate parental authorization or create a session after failed authentication. |
| KI_TCS_03 | TC_5.3; TP §10.4.1 FLA1 | The selected case tests a missing affinity rating, while FLA1 includes both missing and out-of-range values. Preserve TC_5.3 and add boundary and out-of-range checks for the declared 1–5 scale. |

A case oracle specifies the required observations for that case, not every invariant applicable to the scenario. Preserve RAD/SDD/DPD constraints, including the SAP feedback exemption, communication privacy, escalation continuity and audit metadata/timing (see [RAD known issues](../../requirements/rad/known-issues.md)). See [TP known issues](../tp/known-issues.md) and [MT known issues](../../traceability/known-issues.md) for omissions in frame selection and traceability.
