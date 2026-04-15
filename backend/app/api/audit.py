from __future__ import annotations

from datetime import datetime
from io import StringIO
import csv

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import require_roles
from app.models.audit import AuditLog
from app.models.user import UserRole

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get(
    "",
    dependencies=[Depends(require_roles(UserRole.QA_OFFICER, UserRole.SUPERVISOR))],
)
def list_audit(
    target_table: str | None = None,
    target_id: str | None = None,
    since: datetime | None = None,
    limit: int = Query(default=200, le=2000),
    db: Session = Depends(get_db),
):
    q = select(AuditLog).order_by(AuditLog.occurred_at.desc()).limit(limit)
    if target_table:
        q = q.where(AuditLog.target_table == target_table)
    if target_id:
        q = q.where(AuditLog.target_id == target_id)
    if since:
        q = q.where(AuditLog.occurred_at >= since)
    return [
        {
            "id": a.id,
            "occurred_at": a.occurred_at.isoformat(),
            "actor_id": str(a.actor_id) if a.actor_id else None,
            "actor_role": a.actor_role.value if a.actor_role else None,
            "action": a.action,
            "target_table": a.target_table,
            "target_id": a.target_id,
            "payload": a.payload,
            "ip_address": a.ip_address,
        }
        for a in db.scalars(q).all()
    ]


@router.get(
    "/export.csv",
    dependencies=[Depends(require_roles(UserRole.QA_OFFICER))],
)
def export_audit_csv(db: Session = Depends(get_db)):
    rows = db.scalars(select(AuditLog).order_by(AuditLog.id)).all()
    buf = StringIO()
    w = csv.writer(buf)
    w.writerow(["id", "occurred_at", "actor_id", "actor_role", "action",
                "target_table", "target_id", "payload", "ip_address"])
    for a in rows:
        w.writerow([
            a.id, a.occurred_at.isoformat(),
            a.actor_id, a.actor_role.value if a.actor_role else "",
            a.action, a.target_table or "", a.target_id or "",
            a.payload, a.ip_address or "",
        ])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.read()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=audit_log.csv"},
    )
