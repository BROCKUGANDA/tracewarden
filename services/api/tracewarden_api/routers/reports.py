"""Investigation reports: machine-readable JSON and PDF renditions.

A report distinguishes observed records (trace, findings) from the
integrity metadata computed over them. The SHA-256 digest covers the
canonical stored payload, so a reviewer can detect post-hoc edits to the
stored trace; it does not prove the original payload was truthful.
"""

from __future__ import annotations

import hashlib
import io
import json
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from tracewarden_api.config import REPORT_VERSION, Settings
from tracewarden_api.deps import Principal, get_db, get_settings_dep, require_scope
from tracewarden_api.models import FindingRecord, TraceEventRecord, TraceRecord
from tracewarden_api.problems import ProblemError
from tracewarden_api.routers._helpers import audit
from tracewarden_api.schemas.traces import TraceOut

router = APIRouter(tags=["reports"])


def build_report(session: Session, principal: Principal, record: TraceRecord) -> dict[str, Any]:
    events = session.scalars(
        select(TraceEventRecord)
        .where(TraceEventRecord.trace_record_id == record.id)
        .order_by(TraceEventRecord.timestamp)
    ).all()
    findings = session.scalars(
        select(FindingRecord)
        .where(
            FindingRecord.tenant_id == principal.tenant_id,
            FindingRecord.trace_record_id == record.id,
        )
        .order_by(FindingRecord.created_at)
    ).all()
    canonical = json.dumps(
        record.payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return {
        "report_version": REPORT_VERSION,
        "generated_at": datetime.now(UTC).isoformat(),
        "generated_for_tenant_id": principal.tenant_id,
        "trace": TraceOut.model_validate(record).model_dump(mode="json"),
        "integrity": {
            "payload_sha256": hashlib.sha256(canonical).hexdigest(),
            "algorithm": "sha256 over canonical JSON of the stored trace payload",
        },
        "timeline": [
            {
                "event_id": e.event_id,
                "timestamp": e.timestamp.isoformat(),
                "actor": e.actor,
                "action": e.action,
                "tool": e.tool,
                "execution_result": e.execution_result,
                "integrity_hash": e.integrity_hash,
            }
            for e in events
        ],
        "findings": [
            {
                "finding_ref": f.finding_ref,
                "category": f.category,
                "severity": f.severity,
                "confidence": f.confidence,
                "verification_status": f.verification_status,
                "summary": f.summary,
                "policy_reference": f.policy_reference,
                "recommended_action": f.recommended_action,
            }
            for f in findings
        ],
        "limitations": [
            "Findings are detection results, not independently verified conclusions unless verification_status says so.",
            "The payload digest detects changes after receipt; it does not prove source truth.",
            "Events with missing parents or uncertain ordering are reported as stored, without fabricated sequencing.",
        ],
    }


def render_pdf(report: dict[str, Any]) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet

    buffer = io.BytesIO()
    styles = getSampleStyleSheet()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
        topMargin=18 * mm, bottomMargin=18 * mm,
        title=f"TRACEWARDEN investigation report {report['trace']['trace_id']}",
    )
    story = [
        Paragraph("TRACEWARDEN Investigation Report", styles["Title"]),
        Spacer(1, 4 * mm),
        Paragraph(
            f"Trace <font face='Courier'>{report['trace']['trace_id']}</font> · "
            f"report v{report['report_version']} · generated {report['generated_at']}",
            styles["Normal"],
        ),
        Spacer(1, 4 * mm),
        Paragraph("Integrity", styles["Heading2"]),
        Paragraph(
            f"Payload SHA-256: <font face='Courier'>{report['integrity']['payload_sha256']}</font><br/>"
            f"{report['integrity']['algorithm']}",
            styles["Normal"],
        ),
        Spacer(1, 4 * mm),
        Paragraph("Timeline", styles["Heading2"]),
    ]
    rows = [["Time", "Actor", "Action", "Tool", "Result"]]
    for e in report["timeline"]:
        rows.append([
            e["timestamp"], e["actor"], e["action"], e["tool"] or "-", e["execution_result"],
        ])
    table = Table(rows, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#101720")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#243242")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("FONTSIZE", (0, 0), (-1, 0), 9),
    ]))
    story.append(table if len(rows) > 1 else Paragraph("No events recorded.", styles["Normal"]))
    story += [Spacer(1, 4 * mm), Paragraph("Findings", styles["Heading2"])]
    if report["findings"]:
        frows = [["Ref", "Category", "Severity", "Confidence", "Verification"]]
        for f in report["findings"]:
            frows.append([
                f["finding_ref"], f["category"], f["severity"],
                f"{f['confidence']:.2f}", f["verification_status"],
            ])
        ftable = Table(frows, repeatRows=1)
        ftable.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#101720")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#243242")),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
        ]))
        story.append(ftable)
        for f in report["findings"]:
            story.append(Spacer(1, 2 * mm))
            story.append(Paragraph(f"<b>{f['finding_ref']}</b> — {f['summary']}", styles["Normal"]))
            if f.get("recommended_action"):
                story.append(Paragraph(f"Recommended: {f['recommended_action']}", styles["Normal"]))
    else:
        story.append(Paragraph("No findings recorded for this trace.", styles["Normal"]))
    story += [Spacer(1, 4 * mm), Paragraph("Limitations", styles["Heading2"])]
    for note in report["limitations"]:
        story.append(Paragraph(f"• {note}", styles["Normal"]))
    doc.build(story)
    return buffer.getvalue()


@router.get("/traces/{trace_record_id}/report")
def get_trace_report(
    trace_record_id: str,
    request: Request,
    format: str = Query("json", pattern="^(json|pdf)$"),
    principal: Principal = Depends(require_scope()),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> Response:
    record = session.scalar(
        select(TraceRecord).where(
            TraceRecord.id == trace_record_id,
            TraceRecord.tenant_id == principal.tenant_id,
        )
    )
    if record is None:
        raise ProblemError(404, "trace-not-found", "Not Found", detail="Unknown trace.")
    report = build_report(session, principal, record)
    audit(
        session, request, principal, action="report.generate", resource_type="trace",
        resource_id=record.id, detail={"format": format},
    )
    session.commit()
    if format == "pdf":
        return Response(
            render_pdf(report),
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="tracewarden-report-{record.trace_id}.pdf"'
            },
        )
    return Response(
        content=json.dumps(report).encode("utf-8"),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="tracewarden-report-{record.trace_id}.json"'},
    )
