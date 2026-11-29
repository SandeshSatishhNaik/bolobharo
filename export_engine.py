"""BoloBharo V2 — Export Engine for CSV and Clinical PDF Reports.

Generates official clinical summaries, multi-register extracts, and CSV datasets.
"""
from __future__ import annotations

import csv
import io
import os
from typing import Any, Dict, List, Optional

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def generate_visits_csv(visits: List[Dict[str, Any]]) -> str:
    """Generate CSV formatted string of clinical visits and observations."""
    output = io.StringIO()
    fieldnames = [
        "visit_id", "status", "created_at", "confirmed_at", "asha_name",
        "beneficiary_id", "beneficiary_name", "guardian_name", "village", "locality",
        "form_id", "language_code", "zero_edit", "alerts_count", "alerts_list", "notes_count"
    ]
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()

    for v in visits:
        alerts = v.get("alerts", [])
        alerts_str = "; ".join([f"{a.get('id')}:{a.get('level')}" for a in alerts]) if alerts else "None"
        notes = v.get("notes", [])

        writer.writerow({
            "visit_id": v.get("id", ""),
            "status": v.get("status", ""),
            "created_at": v.get("created_at", ""),
            "confirmed_at": v.get("confirmed_at", ""),
            "asha_name": v.get("asha_name", ""),
            "beneficiary_id": v.get("beneficiary_id", ""),
            "beneficiary_name": v.get("spoken_name", ""),
            "guardian_name": v.get("guardian_name", ""),
            "village": v.get("village", ""),
            "locality": v.get("locality", ""),
            "form_id": v.get("form_id", ""),
            "language_code": v.get("language_code", ""),
            "zero_edit": "Yes" if v.get("zero_edit") else "No",
            "alerts_count": len(alerts),
            "alerts_list": alerts_str,
            "notes_count": len(notes) if isinstance(notes, list) else 0,
        })

    return output.getvalue()


def generate_visit_pdf(visit: Dict[str, Any]) -> bytes:
    """Generate professional clinical PDF summary using ReportLab."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, rightMargin=36, leftMargin=36, topMargin=36, bottomMargin=36)
    styles = getSampleStyleSheet()

    # Custom styles
    title_style = ParagraphStyle(
        "DocTitle",
        parent=styles["Heading1"],
        fontSize=20,
        leading=24,
        textColor=colors.HexColor("#0f6b4f"),
        spaceAfter=6
    )
    subtitle_style = ParagraphStyle(
        "DocSubtitle",
        parent=styles["Normal"],
        fontSize=10,
        leading=14,
        textColor=colors.HexColor("#4a5568"),
        spaceAfter=12
    )
    heading_style = ParagraphStyle(
        "SectionHeading",
        parent=styles["Heading2"],
        fontSize=12,
        leading=16,
        textColor=colors.HexColor("#1a202c"),
        spaceBefore=10,
        spaceAfter=6
    )
    normal_style = styles["Normal"]

    story = []

    # Title Banner
    story.append(Paragraph("BoloBharo — Clinical Home Visit Record", title_style))
    story.append(Paragraph("Official Community Health Worker Encounter Summary · Government of India NHM HBNC Protocol", subtitle_style))
    story.append(Spacer(1, 8))

    # Meta Info Table
    v_id = visit.get("id", "N/A")
    asha = visit.get("asha_name", "N/A")
    ben_name = visit.get("spoken_name", "N/A")
    guardian = visit.get("guardian_name", "N/A")
    location = f"{visit.get('locality', '')}, {visit.get('village', '')}".strip(", ")
    status = (visit.get("status") or "draft").upper()
    confirmed = visit.get("confirmed_at") or "Pending Confirmation"

    meta_data = [
        [Paragraph("<b>Visit ID:</b>", normal_style), Paragraph(v_id, normal_style),
         Paragraph("<b>Status:</b>", normal_style), Paragraph(status, normal_style)],
        [Paragraph("<b>ASHA Worker:</b>", normal_style), Paragraph(asha, normal_style),
         Paragraph("<b>Confirmed At:</b>", normal_style), Paragraph(confirmed, normal_style)],
        [Paragraph("<b>Beneficiary:</b>", normal_style), Paragraph(ben_name, normal_style),
         Paragraph("<b>Guardian/Mother:</b>", normal_style), Paragraph(guardian, normal_style)],
        [Paragraph("<b>Locality/Village:</b>", normal_style), Paragraph(location or "N/A", normal_style),
         Paragraph("<b>Language:</b>", normal_style), Paragraph(visit.get("language_code", "hi-IN"), normal_style)],
    ]

    meta_table = Table(meta_data, colWidths=[100, 170, 100, 170])
    meta_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f7fafc")),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e0")),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#e2e8f0")),
        ("PADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(meta_table)
    story.append(Spacer(1, 14))

    # Danger Signs & Referral Alerts
    alerts = visit.get("alerts", [])
    story.append(Paragraph("Clinical Danger Signs & Referral Triage", heading_style))
    if alerts:
        alert_rows = [["Alert ID", "Clinical Observation / Danger Sign", "Triage Urgency"]]
        for a in alerts:
            lvl = a.get("level", "refer").upper()
            alert_rows.append([
                a.get("id", ""),
                a.get("label", ""),
                lvl
            ])
        alert_table = Table(alert_rows, colWidths=[120, 300, 120])
        alert_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#fed7d7")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#9b2c2c")),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#e53e3e")),
            ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#feb2b2")),
            ("PADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(alert_table)
    else:
        story.append(Paragraph("✅ <i>No danger signs detected. All vital observations within normal clinical limits.</i>", normal_style))

    story.append(Spacer(1, 14))

    # Generated Registers
    registers = visit.get("registers", [])
    if registers:
        story.append(Paragraph("Official Registers Filled from Visit", heading_style))
        for reg in registers:
            story.append(Paragraph(f"<b>{reg.get('name', 'Register')}</b>", styles["Heading3"]))
            entries = reg.get("entries", {})
            reg_rows = [["Field", "Recorded Value"]]
            if isinstance(entries, dict):
                for k, v in entries.items():
                    reg_rows.append([str(k), str(v)])
            elif isinstance(entries, list):
                for item in entries:
                    if isinstance(item, dict):
                        reg_rows.append([str(item.get("label", item.get("key", ""))), str(item.get("value", ""))])

            t = Table(reg_rows, colWidths=[240, 300])
            t.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#edf2f7")),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e0")),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#e2e8f0")),
                ("PADDING", (0, 0), (-1, -1), 4),
            ]))
            story.append(t)
            story.append(Spacer(1, 8))

    # Raw Narrative & Spoken Notes
    narrative = visit.get("narrative")
    notes = visit.get("notes", [])
    if narrative or notes:
        story.append(Paragraph("Spoken Narrative & ANM Notes", heading_style))
        if narrative:
            story.append(Paragraph(f"<b>Verbatim ASHA Narrative:</b> <i>\"{narrative}\"</i>", normal_style))
            story.append(Spacer(1, 4))
        if notes:
            for n in notes:
                txt = n.get("text", str(n)) if isinstance(n, dict) else str(n)
                story.append(Paragraph(f"• Note for Supervisor: {txt}", normal_style))

    story.append(Spacer(1, 14))
    # Footer Notice
    footer_text = "Generated by BoloBharo V2 · Synthetic Demonstration Record · Compliant with NHM Guidelines"
    story.append(Paragraph(f"<font size='8' color='#718096'>{footer_text}</font>", normal_style))

    doc.build(story)
    return buf.getvalue()
