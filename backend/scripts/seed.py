"""Seed the database with one user of each role for first-run.

Run inside the backend container, after `alembic upgrade head` (or after
`00_init.sql` has executed via docker entrypoint):

    python -m scripts.seed
"""
from __future__ import annotations

from datetime import date, timedelta

from app.core.db import SessionLocal
from app.core.security import hash_password
from app.models.crm import CRM, DistributionType
from app.models.instrument import Instrument
from app.models.user import User, UserRole


def main() -> None:
    db = SessionLocal()
    try:
        if db.query(User).count() == 0:
            db.add_all([
                User(username="qa",       full_name="Quincy Adams",
                     email="qa@example.org",
                     password_hash=hash_password("ChangeMe!2026"),
                     role=UserRole.QA_OFFICER, qualification_ref="QA-001"),
                User(username="sup",      full_name="Sue Pearson",
                     email="sup@example.org",
                     password_hash=hash_password("ChangeMe!2026"),
                     role=UserRole.SUPERVISOR, qualification_ref="SUP-014"),
                User(username="op",       full_name="Olivia Parker",
                     email="op@example.org",
                     password_hash=hash_password("ChangeMe!2026"),
                     role=UserRole.OPERATOR, qualification_ref="OP-201"),
            ])
        if db.query(Instrument).count() == 0:
            db.add(Instrument(
                asset_tag="FESEM-01", make="Demo Co", model="X-100",
                serial_number="SN-0001", location="Lab A",
                accelerating_voltage_kv=15,
            ))
        if db.query(CRM).count() == 0:
            db.add(CRM(
                designation="DEMO-PITCH-100",
                issuing_body="Demo NMI",
                certificate_number="DEMO-CERT-001",
                si_traceability_chain="DEMO-PITCH-100 -> SI metre",
                nominal_pitch_nm=100,
                standard_uncertainty_nm="0.5",
                coverage_factor_k=2,
                issued_date=date.today() - timedelta(days=30),
                expiry_date=date.today() + timedelta(days=365),
                distribution=DistributionType.NORMAL,
            ))
        db.commit()
        print("Seed complete. Logins: qa/sup/op  password: ChangeMe!2026")
    finally:
        db.close()


if __name__ == "__main__":
    main()
