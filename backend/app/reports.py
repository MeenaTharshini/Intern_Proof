
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    PageBreak,
)


def _safe(value, limit=4000):
    """Escape untrusted text before passing it to ReportLab Paragraph."""
    if value is None:
        return ""
    return escape(str(value)[:limit]).replace("\n", "<br/>")


def _paragraph(value, style):
    return Paragraph(_safe(value, 12000), style)


def _review_complete(analysis):
    evidence = analysis.get("evidence", [])
    valid = {
        "Supported",
        "Partially supported",
        "Insufficient evidence",
        "Unavailable",
        "Conflicting",
    }
    return bool(evidence) and all(
        item.get("evaluator_status") in valid
        for item in evidence
    )


def build_report(submission, analysis):
    buffer = BytesIO()

    summary = analysis.get("summary", {}) or {}
    evidence = analysis.get("evidence", []) or []
    questions = analysis.get("questions", []) or []

    complete = _review_complete(analysis) and bool(submission.get("assessment"))
    report_status = "FINAL — EVALUATOR REVIEW COMPLETE" if complete else "PROVISIONAL — REVIEW PENDING"

    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="SmallCell",
        parent=styles["BodyText"],
        fontSize=7,
        leading=9,
        alignment=TA_LEFT,
        spaceAfter=2,
    ))
    styles.add(ParagraphStyle(
        name="SmallMuted",
        parent=styles["BodyText"],
        fontSize=8,
        leading=10,
        textColor=colors.HexColor("#526174"),
    ))

    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=15 * mm,
        leftMargin=15 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title="InternProof Evaluation Report",
        author="InternProof",
    )

    story = [
        Paragraph("InternProof", styles["Title"]),
        Paragraph("Evidence-Driven Project Evaluation Report", styles["Heading2"]),
        Spacer(1, 5 * mm),
        Paragraph(_safe(report_status), styles["Heading3"]),
        Spacer(1, 4 * mm),
    ]

    metadata = [
        ["Intern", _paragraph(submission.get("intern_name", ""), styles["BodyText"])],
        ["Email", _paragraph(submission.get("email", ""), styles["BodyText"])],
        ["Project", _paragraph(submission.get("title", ""), styles["BodyText"])],
        ["Repository", _paragraph(submission.get("github_url", ""), styles["BodyText"])],
        ["Commit inspected", _paragraph(summary.get("commit_sha", "Not recorded"), styles["BodyText"])],
        ["Analysis time", _paragraph(analysis.get("analysed_at", "Not recorded"), styles["BodyText"])],
    ]

    meta_table = Table(metadata, colWidths=[38 * mm, 135 * mm])
    meta_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EEF2F6")),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.extend([meta_table, Spacer(1, 6 * mm)])

    story.append(Paragraph("Inspection overview", styles["Heading2"]))

    overview_rows = [
        ["Files inspected", str(summary.get("files_inspected", 0))],
        ["Python functions", str(summary.get("python_functions", 0))],
        ["Python classes", str(summary.get("python_classes", 0))],
        ["Inspection complete", str(summary.get("inspection_complete", False))],
        ["Evidence method", str(summary.get("evidence_method", "Not recorded"))],
        ["Detected languages", ", ".join(summary.get("languages_detected", []))],
    ]

    overview_table = Table(overview_rows, colWidths=[48 * mm, 125 * mm])
    overview_table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.extend([overview_table, Spacer(1, 5 * mm)])

    warnings = summary.get("inspection_warnings", [])
    if warnings:
        story.append(Paragraph("Inspection warnings", styles["Heading3"]))
        for warning in warnings[:20]:
            story.append(_paragraph("• " + str(warning), styles["SmallMuted"]))
        story.append(Spacer(1, 3 * mm))

    story.append(Paragraph("Evidence and evaluator decisions", styles["Heading2"]))

    rows = [[
        "Criterion",
        "System finding",
        "Evaluator decision",
        "Evidence references",
    ]]

    for item in evidence:
        source_text = []
        for source in item.get("sources", [])[:5]:
            if isinstance(source, dict):
                path = source.get("path", "Unknown path")
                start = source.get("line_start")
                end = source.get("line_end")
                location = f"{path}"
                if start is not None:
                    location += f":{start}"
                    if end and end != start:
                        location += f"–{end}"
                source_text.append(location)

        rows.append([
            _paragraph(item.get("criterion", ""), styles["SmallCell"]),
            _paragraph(
                f"{item.get('status', '')}\n{item.get('explanation', '')}",
                styles["SmallCell"],
            ),
            _paragraph(
                f"{item.get('evaluator_status', 'Pending')}\n"
                f"{item.get('evaluator_note', '')}",
                styles["SmallCell"],
            ),
            _paragraph("\n".join(source_text) or "No direct reference", styles["SmallCell"]),
        ])

    for row in rows[1:]:
        for label, cell in zip(("Criterion", "System finding", "Evaluator decision", "Evidence"), row):
            story.extend([Paragraph(f"<b>{label}</b>", styles["SmallMuted"]), cell])
        story.append(Spacer(1, 4 * mm))

    if questions:
        story.append(Paragraph("Technical questions", styles["Heading2"]))
        for question in questions:
            state = "Approved" if question.get("approved") else "Not approved"
            story.append(_paragraph(
                f"{question.get('type', 'Question')} — {state}",
                styles["Heading4"],
            ))
            story.append(_paragraph(question.get("question", ""), styles["BodyText"]))
            story.append(Spacer(1, 2 * mm))

    viva = submission.get("viva")
    if viva and viva.get("rating"):
        story.append(Paragraph("Live code viva", styles["Heading2"]))
        for text in (f"{viva['path']}, line {viva['line']}: {viva['name']}", viva["code"], viva["question"],
                     f"Rating {viva['rating']} of 4. {viva['note']} (recorded by {viva.get('by', '')})"):
            story.append(_paragraph(text, styles["BodyText"]))

    final = submission.get("assessment")
    if final:
        def line(text):
            story.append(_paragraph(text, styles["BodyText"]))
        story.append(Paragraph("Student answers", styles["Heading2"]))
        for item in submission.get("student_answers", []):
            verdict = final["answer_reviews"].get(item["question_id"], {})
            line(f"Question: {item['question']}")
            line(f"Answer: {item['answer']}")
            line(f"{verdict.get('decision', '')}: {verdict.get('note', '')}")
        story.append(Paragraph("Competency rubric (1-4)", styles["Heading2"]))
        for key, row in final["rubric"].items():
            line(f"{key.replace('_', ' ').title()}: {row['rating']}. {row['rationale']}")
        for name, row in (final.get("criteria") or {}).items():
            line(f"Cohort criterion, {name}: {row['rating']} of 4. {row['rationale']}")
        if final.get("weighted_score"):
            line(f"Weighted score: {final['weighted_score']} of 4")
        contrib = submission.get("contributions")
        if contrib:
            line(f"Commits by {contrib['username']}: {contrib['own']} of the latest {contrib['total']}")
        story.append(Paragraph("Final decision", styles["Heading2"]))
        line(f"{final['recommendation']}. {final['conclusion']}")
        line(f"Finalised by {final['finalized_by']} on {final['finalized_at']}")

    story.append(Paragraph("Limitations and interpretation", styles["Heading2"]))
    story.append(_paragraph(
        summary.get(
            "limitations",
            "Static indicators are decision support and require human verification.",
        ),
        styles["BodyText"],
    ))
    story.append(Spacer(1, 3 * mm))
    story.append(_paragraph(
        "This report does not establish authorship, individual contribution, "
        "runtime correctness, successful test execution, security certification, "
        "or student competence. The evaluator is responsible for verifying "
        "claims and making the final decision.",
        styles["Italic"],
    ))

    document.build(story)
    return buffer.getvalue()
