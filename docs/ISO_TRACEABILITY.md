# ISO Traceability Matrix

Mapping of standards' clauses to source code locations. Each row is a single
auditable point.

## ISO 16700:2016 — Microscopes — Magnification calibration

| § | Requirement | Implementation |
|---|---|---|
| 4 | Instrument identification & metadata | `backend/app/models/instrument.py`, `backend/app/api/instruments.py` |
| 5 | Calibration procedure (sequence) | `backend/app/workflow/state_machine.py` |
| 6 | Reference materials – traceability, expiry | `backend/app/models/crm.py`, `backend/app/api/crm.py`, guard `_guard_image_acquisition` |
| 6.4 | CRM expiry blocks workflow; ≤ 60 d advisory | `WorkflowEngine` + audit `crm.expiry_warning` |
| 7 | Uncertainty evaluation per GUM | `backend/app/uncertainty/gum.py` |
| 8 | Calibration certificate content | `backend/app/pdf/certificate.py` |
| 9 | Records (audit trail) | `audit_log` table + `record_audit()` |

## ISO/IEC 17025:2017 — Testing & calibration laboratories

| § | Requirement | Implementation |
|---|---|---|
| 6.2 | Personnel competence | `users.qualification_ref`, `qualified_until`, RBAC |
| 6.5 | Metrological traceability to SI | `crm.si_traceability_chain` mandatory + on certificate |
| 7.5 | Technical records | All measurements / budgets persisted with timestamps |
| 7.7 | Independence of reviewer | DB CHECK `supervisor_must_differ` + `_guard_supervisor_review` |
| 7.8 | Reporting of results | PDF includes lab, item, method, conditions, U, k, validity |
| 7.8.6 | Decision rule (binary, w=0) | `pass_fail = abs(dev) <= U`, stated on certificate |
| 7.10 | Non-conformance handling | `ncrs` table + `/sessions/{id}/ncr` endpoints |
| 8.4 | Control of records (immutable) | `audit_log_immutable()` trigger |

## JCGM 100:2008 (GUM)

| § | Requirement | Implementation |
|---|---|---|
| 4.2 | Type A standard uncertainty (`s/√n`) | `calculate_uncertainty()` |
| 4.3 / F.2 | Distribution divisors (Normal / Rect / Tri / U) | `DIVISORS` table |
| 5.1.2 | Combined std uncertainty (sum-of-squares) | `u_c = sqrt(Σ u_i²)` |
| G.4 | Welch-Satterthwaite effective DoF | `v_eff = u_c⁴ / Σ (u_i⁴/v_i)` |
| G.6 | Coverage factor from t-distribution | `coverage_factor_from_dof()` |
| 6.2.1 | Expanded uncertainty `U = k·u_c` | `expanded_u_nm` |

## ISO 13528 — Inter-laboratory comparison (E_n number)

| § | Requirement | Implementation |
|---|---|---|
| 9.5 | E_n calculation | `en_ratio = |dev| / sqrt(U² + U_crm²)` on certificate |
