# FESEM Calibration System (ISO 16700 / ISO 17025 Compliant)

A full-stack application for calibrating Field Emission Scanning Electron
Microscopes (FESEM) in strict accordance with **ISO 16700** (microscope
magnification calibration) and **ISO/IEC 17025** (testing & calibration
laboratory competence). All measurement uncertainty calculations follow the
**JCGM 100:2008 (GUM)** Guide to the Expression of Uncertainty in Measurement.

## Architecture

| Layer       | Stack                                                   |
|-------------|---------------------------------------------------------|
| Frontend    | React 18 + TypeScript + Vite + React Hook Form + Zod    |
| State       | XState (7-step workflow), TanStack Query                |
| Backend     | FastAPI + Python 3.11 + Pydantic v2 + SQLAlchemy 2      |
| Database    | PostgreSQL 15 (Row-Level Security, JSONB)               |
| PDF         | ReportLab (ISO 17025 certificate layout)                |
| Auth        | JWT (RS256) + bcrypt, RBAC (Operator/Supervisor/QA)     |
| Storage     | S3-compatible object store (MinIO) with SHA-256         |

## ISO 16700 Module Map

| Module            | ISO 16700 § | Code Path                        |
|-------------------|-------------|----------------------------------|
| Instrument Reg.   | §4          | `backend/app/api/instruments.py` |
| Workflow Engine   | §5          | `backend/app/workflow/`          |
| CRM Registry      | §6          | `backend/app/api/crm.py`         |
| Uncertainty Calc. | §7 (GUM)    | `backend/app/uncertainty/`       |
| Certificate       | §8          | `backend/app/pdf/`               |
| Audit Trail       | §9          | `backend/app/services/audit.py`  |
| NCR               | §10         | `backend/app/api/ncr.py`         |

## Compliance Enforcement Points

1. **CRM expiry** — Workflow start blocked if CRM expired; warn ≤60 days.
2. **Uncertainty completeness** — All five contributions (CRM, repeatability,
   distortion, drift, stage) required before combined `u_c` is computed.
3. **Supervisor independence** — DB constraint: reviewer ≠ operator.
4. **Linear workflow** — State machine rejects out-of-order transitions.
5. **Immutable audit** — Append-only table; row updates blocked by trigger.

## Running

```bash
docker compose up -d           # Postgres + MinIO + backend + frontend
cd backend && alembic upgrade head
cd backend && pytest            # GUM examples must pass
```

See `docs/` for the full ISO traceability matrix.
