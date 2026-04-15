"""Workflow rules unit-tested without SQLAlchemy by inspecting the same table."""
from __future__ import annotations

import importlib
import sys


def _load_state_machine_without_models():
    """Stub heavy deps so we can import workflow.state_machine in isolation."""
    if "app.workflow.state_machine" in sys.modules:
        return sys.modules["app.workflow.state_machine"]

    # Minimal stub modules so the imports inside state_machine succeed
    # without requiring SQLAlchemy / boto3 to be installed.
    import types
    import enum

    # app.models.session.WorkflowState
    fake_session = types.ModuleType("app.models.session")
    class WorkflowState(str, enum.Enum):
        CHECK_IN = "CHECK_IN"
        CRM_SELECTION = "CRM_SELECTION"
        IMAGE_ACQUISITION = "IMAGE_ACQUISITION"
        MEASUREMENT_ENTRY = "MEASUREMENT_ENTRY"
        UNCERTAINTY_CALCULATION = "UNCERTAINTY_CALCULATION"
        SUPERVISOR_REVIEW = "SUPERVISOR_REVIEW"
        CERTIFICATE_ISSUED = "CERTIFICATE_ISSUED"
        NCR_RAISED = "NCR_RAISED"
        CANCELLED = "CANCELLED"

    class MeasurementAxis(str, enum.Enum):
        X = "X"; Y = "Y"

    fake_session.WorkflowState = WorkflowState
    fake_session.MeasurementAxis = MeasurementAxis
    fake_session.Measurement = type("Measurement", (), {})
    fake_session.SessionImage = type("SessionImage", (), {})
    fake_session.CalibrationSession = type("CalibrationSession", (), {})
    fake_session.WorkflowTransition = type("WorkflowTransition", (), {})
    sys.modules["app.models.session"] = fake_session

    fake_user = types.ModuleType("app.models.user")
    class UserRole(str, enum.Enum):
        OPERATOR = "OPERATOR"; SUPERVISOR = "SUPERVISOR"; QA_OFFICER = "QA_OFFICER"
    fake_user.UserRole = UserRole
    fake_user.User = type("User", (), {})
    sys.modules["app.models.user"] = fake_user

    fake_crm = types.ModuleType("app.models.crm")
    fake_crm.CRM = type("CRM", (), {})
    sys.modules["app.models.crm"] = fake_crm

    fake_uncert = types.ModuleType("app.models.uncertainty")
    fake_uncert.UncertaintyBudget = type("UncertaintyBudget", (), {})
    sys.modules["app.models.uncertainty"] = fake_uncert

    fake_audit = types.ModuleType("app.services.audit")
    fake_audit.record_audit = lambda *a, **k: None
    sys.modules["app.services.audit"] = fake_audit

    # SQLAlchemy stubs (only what state_machine touches at import time)
    sqla = types.ModuleType("sqlalchemy")
    sqla.select = lambda *a, **k: None
    sys.modules["sqlalchemy"] = sqla
    sqla_orm = types.ModuleType("sqlalchemy.orm")
    sqla_orm.Session = type("Session", (), {})
    sys.modules["sqlalchemy.orm"] = sqla_orm

    return importlib.import_module("app.workflow.state_machine")


sm = _load_state_machine_without_models()
WorkflowState = sm.WorkflowState
ALLOWED_TRANSITIONS = sm.ALLOWED_TRANSITIONS


def test_check_in_can_only_go_to_crm_or_cancel():
    assert ALLOWED_TRANSITIONS[WorkflowState.CHECK_IN] == {
        WorkflowState.CRM_SELECTION, WorkflowState.CANCELLED,
    }


def test_certificate_is_terminal():
    assert ALLOWED_TRANSITIONS[WorkflowState.CERTIFICATE_ISSUED] == set()


def test_no_skipping_steps():
    assert WorkflowState.CERTIFICATE_ISSUED not in ALLOWED_TRANSITIONS[
        WorkflowState.MEASUREMENT_ENTRY
    ]


def test_ncr_resumes_to_measurement_entry():
    assert WorkflowState.MEASUREMENT_ENTRY in ALLOWED_TRANSITIONS[
        WorkflowState.NCR_RAISED
    ]


def test_supervisor_review_can_reject_to_ncr():
    assert WorkflowState.NCR_RAISED in ALLOWED_TRANSITIONS[
        WorkflowState.SUPERVISOR_REVIEW
    ]


def test_full_happy_path_chain():
    """The 7-step ISO 16700 forward path must be reachable in sequence."""
    chain = [
        WorkflowState.CHECK_IN, WorkflowState.CRM_SELECTION,
        WorkflowState.IMAGE_ACQUISITION, WorkflowState.MEASUREMENT_ENTRY,
        WorkflowState.UNCERTAINTY_CALCULATION, WorkflowState.SUPERVISOR_REVIEW,
        WorkflowState.CERTIFICATE_ISSUED,
    ]
    for a, b in zip(chain[:-1], chain[1:], strict=True):
        assert b in ALLOWED_TRANSITIONS[a], f"{a} -> {b} should be allowed"
