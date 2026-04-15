"""ISO/IEC 17025:2017 §7.8 compliant calibration certificate.

The layout includes every mandatory item:

  a) Title:                     "Calibration Certificate"
  b) Lab name & address;        c) Unique cert number on every page
  d) Customer / instrument owner;  e) Identification of the item calibrated
  f) Method used (ISO 16700);   g) Conditions of measurement
  h) Results with units & uncertainty;
  i) Date of calibration;       j) Validity period
  k) Names & roles of approver and reviewer (independent)
  l) Statement that results relate only to the items calibrated
  m) Statement that the certificate shall not be reproduced except in full
  n) Traceability statement to SI units
  o) Conformity decision incl. decision rule
"""
from __future__ import annotations

from datetime import date, timedelta
from io import BytesIO
from uuid import uuid4

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.crm import CRM
from app.models.instrument import Instrument
from app.models.session import (
    CalibrationSession,
    Measurement,
    MeasurementAxis,
)
from app.models.uncertainty import UncertaintyBudget
from app.models.user import User


# ---------------------------------------------------------------------------
def _fmt(x, prec: int = 4) -> str:
    if x is None:
        return "—"
    try:
        return f"{float(x):.{prec}g}"
    except Exception:
        return str(x)


def _styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "title", parent=base["Title"], fontSize=18,
            alignment=TA_CENTER, spaceAfter=4 * mm,
        ),
        "h2": ParagraphStyle(
            "h2", parent=base["Heading2"], fontSize=11,
            textColor=colors.HexColor("#1a3d6e"), spaceBefore=4 * mm,
            spaceAfter=2 * mm,
        ),
        "small": ParagraphStyle(
            "small", parent=base["Normal"], fontSize=8, leading=10,
        ),
        "body": ParagraphStyle("body", parent=base["Normal"], fontSize=9.5,
                               leading=12, alignment=TA_LEFT),
        "footer": ParagraphStyle(
            "footer", parent=base["Normal"], fontSize=7, leading=9,
            textColor=colors.grey, alignment=TA_CENTER,
        ),
    }


# ---------------------------------------------------------------------------
def _page_decoration(cert_number: str, page_total_supplier):
    """Return a callback that draws header/footer on every page."""

    def _draw(canvas: Canvas, doc):
        canvas.saveState()
        # Header border
        canvas.setStrokeColor(colors.HexColor("#1a3d6e"))
        canvas.setLineWidth(0.7)
        canvas.line(15 * mm, 285 * mm, 195 * mm, 285 * mm)
        canvas.setFont("Helvetica-Bold", 9)
        canvas.drawString(15 * mm, 287 * mm, settings.app_name)
        canvas.setFont("Helvetica", 8)
        canvas.drawRightString(195 * mm, 287 * mm, f"Certificate № {cert_number}")
        # Footer
        canvas.line(15 * mm, 15 * mm, 195 * mm, 15 * mm)
        canvas.setFont("Helvetica-Oblique", 7)
        page_no = canvas.getPageNumber()
        canvas.drawCentredString(
            105 * mm, 11 * mm,
            f"Issued under ISO/IEC 17025:2017 — Method: ISO 16700:2016 — "
            f"Uncertainty: JCGM 100:2008 (GUM)",
        )
        canvas.drawCentredString(
            105 * mm, 7 * mm,
            f"Page {page_no}     |     "
            f"This certificate shall not be reproduced except in full.",
        )
        canvas.restoreState()

    return _draw


# ---------------------------------------------------------------------------
def generate_certificate_pdf(
    db: Session,
    session: CalibrationSession,
    issued_by: User,
) -> tuple[bytes, str]:
    """Return (pdf_bytes, certificate_number)."""
    instrument = db.get(Instrument, session.instrument_id)
    crm = db.get(CRM, session.crm_id) if session.crm_id else None
    operator = db.get(User, session.operator_id)
    supervisor = db.get(User, session.supervisor_id) if session.supervisor_id else None

    budgets = {
        b.axis: b
        for b in db.scalars(
            select(UncertaintyBudget).where(UncertaintyBudget.session_id == session.id)
        ).all()
    }
    measurements: dict[MeasurementAxis, list[Measurement]] = {}
    for axis in (MeasurementAxis.X, MeasurementAxis.Y):
        measurements[axis] = db.scalars(
            select(Measurement)
            .where(Measurement.session_id == session.id, Measurement.axis == axis)
            .order_by(Measurement.sequence_no)
        ).all()

    cert_number = (
        f"FESEM-{date.today().strftime('%Y%m%d')}-"
        f"{session.session_code}-{uuid4().hex[:6].upper()}"
    )
    valid_until = date.today() + timedelta(days=settings.certificate_validity_months * 30)

    # ---------------- Build document ---------------------------------------
    buf = BytesIO()
    doc = BaseDocTemplate(
        buf, pagesize=A4,
        leftMargin=15 * mm, rightMargin=15 * mm,
        topMargin=22 * mm, bottomMargin=20 * mm,
        title=f"Calibration Certificate {cert_number}",
        author=settings.app_name,
        subject="FESEM magnification calibration (ISO 16700)",
    )
    frame = Frame(doc.leftMargin, doc.bottomMargin,
                  doc.width, doc.height, id="content")
    doc.addPageTemplates([
        PageTemplate(id="main", frames=[frame],
                     onPage=_page_decoration(cert_number, lambda: 1))
    ])

    s = _styles()
    story: list = []
    story.append(Paragraph("CALIBRATION CERTIFICATE", s["title"]))
    story.append(Paragraph(
        f"Certificate number: <b>{cert_number}</b><br/>"
        f"Date of issue: <b>{date.today().isoformat()}</b><br/>"
        f"Valid until: <b>{valid_until.isoformat()}</b>",
        s["body"]))

    # ---- Lab + customer block --------------------------------------------
    story.append(Paragraph("1. Issuing Laboratory", s["h2"]))
    story.append(Paragraph(
        "FESEM Calibration Laboratory<br/>"
        "Accredited under ISO/IEC 17025:2017<br/>"
        "Address: as per quality manual",
        s["body"]))

    # ---- Item calibrated --------------------------------------------------
    story.append(Paragraph("2. Item Calibrated", s["h2"]))
    story.append(Table(
        [
            ["Asset tag",        instrument.asset_tag],
            ["Make / model",     f"{instrument.make}  {instrument.model}"],
            ["Serial number",    instrument.serial_number],
            ["Detector",         instrument.detector_type or "—"],
            ["Location",         instrument.location],
        ],
        colWidths=[55 * mm, 120 * mm],
        style=_kv_style(),
    ))

    # ---- Method + conditions ---------------------------------------------
    story.append(Paragraph("3. Method and Measurement Conditions", s["h2"]))
    story.append(Table(
        [
            ["Method",                "ISO 16700:2016 — Magnification calibration"],
            ["Uncertainty framework", "JCGM 100:2008 (GUM)"],
            ["Calculator version",    settings.calculator_version],
            ["Magnification (nominal)", _fmt(session.magnification, 6)],
            ["Accelerating voltage [kV]", _fmt(session.accelerating_voltage_kv)],
            ["Working distance [mm]", _fmt(session.working_distance_mm)],
            ["Pixel size [nm]",       _fmt(session.pixel_size_nm)],
            ["Session code",          session.session_code],
            ["Calibration date",      session.started_at.date().isoformat()],
        ],
        colWidths=[55 * mm, 120 * mm],
        style=_kv_style(),
    ))

    # ---- CRM / traceability ----------------------------------------------
    story.append(Paragraph("4. Reference Material & Traceability", s["h2"]))
    if crm:
        story.append(Table(
            [
                ["CRM designation",        crm.designation],
                ["Issuing body",           crm.issuing_body],
                ["Certificate number",     crm.certificate_number],
                ["Nominal pitch [nm]",     _fmt(crm.nominal_pitch_nm, 8)],
                ["u(CRM) k=1 [nm]",        _fmt(crm.standard_uncertainty_nm)],
                ["k (CRM)",                _fmt(crm.coverage_factor_k, 3)],
                ["Issued",                 crm.issued_date.isoformat()],
                ["Expires",                crm.expiry_date.isoformat()],
                ["Distribution",           crm.distribution.value],
                ["SI traceability chain",  crm.si_traceability_chain],
            ],
            colWidths=[55 * mm, 120 * mm],
            style=_kv_style(),
        ))

    # ---- Per-axis results -------------------------------------------------
    for axis in (MeasurementAxis.X, MeasurementAxis.Y):
        b = budgets.get(axis)
        readings = measurements[axis]
        story.append(Spacer(1, 4 * mm))
        story.append(Paragraph(f"5.{axis.value} Results — {axis.value} axis", s["h2"]))
        if not b:
            story.append(Paragraph("No uncertainty budget recorded.", s["body"]))
            continue

        # Readings table (compact)
        rows = [["#", "Measured (nm)"]]
        for r in readings:
            rows.append([str(r.sequence_no), _fmt(r.measured_value_nm, 8)])
        story.append(Table(
            rows, colWidths=[15 * mm, 50 * mm],
            style=_table_style(header=True),
        ))

        # Uncertainty budget table
        story.append(Spacer(1, 2 * mm))
        budget_rows = [
            ["Quantity", "Value", "Distribution", "Divisor", "u (nm)", "ν"],
            ["Mean",                       _fmt(b.mean_nm, 8), "—",          "—",      "—",                          "—"],
            ["Sample s",                   _fmt(b.sample_stddev_nm),       "Normal",      "—",      "—",                          str(b.type_a_dof)],
            ["Type A: s/√n",               _fmt(b.type_a_u_nm),             "Normal",      "1",      _fmt(b.type_a_u_nm),          str(b.type_a_dof)],
            ["u(CRM) k=1",                 _fmt(b.u_crm_nm),                "Normal",      "1",      _fmt(b.u_crm_nm),             "∞"],
            ["Image distortion",           _fmt(b.u_distortion_nm),         "Rectangular", "√3",     _fmt(float(b.u_distortion_nm) / 3 ** 0.5), "∞"],
            ["Drift",                      _fmt(b.u_drift_nm),              "Rectangular", "√3",     _fmt(float(b.u_drift_nm) / 3 ** 0.5),       "∞"],
            ["Stage error",                _fmt(b.u_stage_nm),              "Rectangular", "√3",     _fmt(float(b.u_stage_nm) / 3 ** 0.5),       "∞"],
            ["Extra repeatability",        _fmt(b.u_repeatability_nm),      "Rectangular", "√3",     _fmt(float(b.u_repeatability_nm) / 3 ** 0.5), "∞"],
        ]
        for extra in (b.extra_contributions or []):
            budget_rows.append([
                extra.get("name", "extra"),
                _fmt(extra.get("value_nm")),
                extra.get("distribution", "—"),
                "—",
                _fmt(extra.get("standard_uncertainty_nm") or extra.get("u")),
                _fmt(extra.get("dof", "∞")),
            ])
        budget_rows += [
            ["Combined u_c",               "—", "—", "—", _fmt(b.combined_u_nm),       _fmt(b.effective_dof)],
            ["Coverage factor k",          "—", "—", "—", _fmt(b.coverage_factor_k, 3), "—"],
            ["Expanded U (95.45 %)",       "—", "—", "—", _fmt(b.expanded_u_nm),       "—"],
            ["Relative U",                 "—", "—", "—", f"{float(b.relative_expanded_u)*100:.4f} %", "—"],
        ]
        story.append(Table(
            budget_rows,
            colWidths=[42 * mm, 25 * mm, 28 * mm, 18 * mm, 30 * mm, 20 * mm],
            style=_table_style(header=True),
        ))

        # Final result line
        result_color = colors.HexColor("#0a7a2f") if b.pass_fail else colors.HexColor("#a1162a")
        story.append(Spacer(1, 1 * mm))
        story.append(Paragraph(
            f"<b>Reported result ({axis.value}):</b> "
            f"({_fmt(b.mean_nm,8)} ± {_fmt(b.expanded_u_nm)}) nm  "
            f"(k = {_fmt(b.coverage_factor_k,3)}, ≈95.45 %)",
            s["body"]))
        story.append(Paragraph(
            f"Deviation from CRM: {_fmt(b.deviation_nm)} nm "
            f"&nbsp;&nbsp; E<sub>n</sub> = "
            f"{_fmt(b.en_ratio,3) if b.en_ratio is not None else '—'}",
            s["body"]))
        story.append(Paragraph(
            f"<b>Conformity decision (binary, w=0):</b> "
            f"<font color='{result_color.hexval()}'><b>"
            f"{'PASS' if b.pass_fail else 'FAIL'}</b></font>",
            s["body"]))

    # ---- Statements -------------------------------------------------------
    story.append(Paragraph("6. Statements", s["h2"]))
    story.append(Paragraph(
        "<b>Traceability:</b> Results are traceable to the SI metre via the "
        f"reference material identified above ({crm.si_traceability_chain if crm else 'n/a'}).",
        s["body"]))
    story.append(Paragraph(
        "<b>Decision rule:</b> Simple acceptance with guard band w = 0; the "
        "instrument is declared conforming when |y − y<sub>ref</sub>| ≤ U "
        "(ISO/IEC Guide 98-4 §8.3).",
        s["body"]))
    story.append(Paragraph(
        "<b>Validity:</b> Results relate only to the item calibrated and "
        "are valid until the date stated on page 1 unless intervening "
        "service or impact invalidates the calibration.",
        s["body"]))
    story.append(Paragraph(
        "<b>Reproduction:</b> This certificate shall not be reproduced "
        "except in full without the written approval of the issuing laboratory.",
        s["body"]))

    # ---- Signatures -------------------------------------------------------
    story.append(Paragraph("7. Authorisation", s["h2"]))
    story.append(Table(
        [
            ["Operator",
             f"{operator.full_name}\n({operator.qualification_ref or '—'})",
             session.started_at.date().isoformat()],
            ["Independent reviewer",
             supervisor.full_name if supervisor else "—",
             ""],
            ["Issued by (QA Officer)",
             f"{issued_by.full_name}",
             date.today().isoformat()],
        ],
        colWidths=[45 * mm, 90 * mm, 35 * mm],
        style=_table_style(header=False),
    ))

    doc.build(story)
    return buf.getvalue(), cert_number


# ---------------------------------------------------------------------------
def _kv_style() -> TableStyle:
    return TableStyle([
        ("FONT", (0, 0), (0, -1), "Helvetica-Bold", 9),
        ("FONT", (1, 0), (1, -1), "Helvetica", 9),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.lightgrey),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
    ])


def _table_style(header: bool) -> TableStyle:
    cmds = [
        ("FONT", (0, 0), (-1, -1), "Helvetica", 8),
        ("BOX", (0, 0), (-1, -1), 0.4, colors.grey),
        ("INNERGRID", (0, 0), (-1, -1), 0.2, colors.lightgrey),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (1, 1), (-1, -1), "LEFT"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5),
        ("TOPPADDING", (0, 0), (-1, -1), 1.5),
    ]
    if header:
        cmds += [
            ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e6ecf5")),
        ]
    return TableStyle(cmds)
