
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


def _table_style(header=True):
    commands = [
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]

    if header:
        commands.append(
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EEF2F6"))
        )

    return TableStyle(commands)


def _add_code_quality_section(story, analysis, styles):
    """Add static Python code-quality results to the PDF report."""

    quality = analysis.get("code_quality", {}) or {}
    quality_files = quality.get("files", []) or []

    story.append(
        Paragraph("Code Quality Analysis", styles["Heading2"])
    )

    if not quality:
        story.append(
            _paragraph(
                "Code quality analysis is not available for this report.",
                styles["SmallMuted"],
            )
        )
        story.append(Spacer(1, 5 * mm))
        return

    level_counts = {
        "Low": 0,
        "Moderate": 0,
        "High": 0,
    }

    total_functions = 0
    total_findings = 0
    syntax_errors = 0
    all_findings = []

    file_rows = [[
        _paragraph("Python file", styles["SmallHeader"]),
        _paragraph("Functions", styles["SmallHeader"]),
        _paragraph("High complexity", styles["SmallHeader"]),
        _paragraph("Maintainability findings", styles["SmallHeader"]),
        _paragraph("Syntax status", styles["SmallHeader"]),
    ]]

    for file_result in quality_files:
        if not isinstance(file_result, dict):
            continue

        path = file_result.get("path", "Unknown")
        complexity = file_result.get("complexity", {}) or {}
        maintainability = file_result.get("maintainability", {}) or {}

        functions = complexity.get("functions", []) or []
        findings = maintainability.get("findings", []) or []

        total_functions += complexity.get(
            "total_functions",
            len(functions),
        )

        total_findings += maintainability.get(
            "total_findings",
            len(findings),
        )

        high_count = 0

        for function in functions:
            level = function.get("level", "")

            if level in level_counts:
                level_counts[level] += 1

            if level == "High":
                high_count += 1

        if complexity.get("status") == "error":
            syntax_status = "Syntax error"
            syntax_errors += 1
        else:
            syntax_status = "Parsed"

        file_rows.append([
            _paragraph(path, styles["SmallCell"]),
            str(complexity.get("total_functions", len(functions))),
            str(high_count),
            str(maintainability.get("total_findings", len(findings))),
            syntax_status,
        ])

        for finding in findings:
            if isinstance(finding, dict):
                all_findings.append({
                    "path": path,
                    **finding,
                })

    # Summary metrics
    quality_summary = [
        ["Python files analysed", str(quality.get("scanned_python_files", 0))],
        ["Python files skipped", str(quality.get("skipped_python_files", 0))],
        ["Functions analysed", str(total_functions)],
        ["Low complexity functions (reported)", str(level_counts["Low"])],
        ["Moderate complexity functions (reported)", str(level_counts["Moderate"])],
        ["High complexity functions (reported)", str(level_counts["High"])],
        ["Maintainability findings", str(total_findings)],
        ["Files with syntax errors", str(syntax_errors)],
    ]

    summary_table = Table(
        quality_summary,
        colWidths=[75 * mm, 98 * mm],
    )

    summary_table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EEF2F6")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))

    story.extend([
        summary_table,
        Spacer(1, 4 * mm),
    ])

    # File-level results
    if len(file_rows) > 1:
        story.append(
            Paragraph("File-level results", styles["Heading3"])
        )

        file_table = Table(
            file_rows,
            colWidths=[
                65 * mm,
                18 * mm,
                25 * mm,
                40 * mm,
                25 * mm,
            ],
            repeatRows=1,
            hAlign="LEFT",
        )

        file_table.setStyle(_table_style())

        story.extend([
            file_table,
            Spacer(1, 4 * mm),
        ])

    # Individual maintainability findings
    if all_findings:
        story.append(
            Paragraph(
                "Maintainability Findings (first 20)",
                styles["Heading3"],
            )
        )

        for finding in all_findings[:20]:
            description = (
                f"{finding.get('path', 'Unknown')} — "
                f"{finding.get('name', 'Unknown')} "
                f"(line {finding.get('line', 'N/A')}): "
                f"{finding.get('message', 'Finding detected')} "
                f"[{finding.get('severity', 'unspecified')} severity]"
            )

            story.append(
                _paragraph(description, styles["SmallCell"])
            )

        if len(all_findings) > 20:
            story.append(
                _paragraph(
                    f"{len(all_findings) - 20} additional findings "
                    "are not displayed in this report.",
                    styles["SmallMuted"],
                )
            )

    # Explain metric truncation
    truncated_files = []

    for file_result in quality_files:
        if not isinstance(file_result, dict):
            continue

        complexity = file_result.get("complexity", {}) or {}
        maintainability = file_result.get("maintainability", {}) or {}

        if (
            complexity.get("truncated")
            or maintainability.get("truncated")
        ):
            truncated_files.append(file_result.get("path", "Unknown"))

    if truncated_files:
        story.append(
            _paragraph(
                "Some per-file function metrics or findings were limited "
                "by configured output limits. Complexity-level counts "
                "above reflect the function records included in the report, "
                "not necessarily every function analysed.",
                styles["SmallMuted"],
            )
        )

    # Analysis warnings
    quality_warnings = quality.get("warnings", [])

    if quality_warnings:
        story.append(
            Paragraph("Code Quality Warnings", styles["Heading3"])
        )

        for warning in quality_warnings[:10]:
            if not isinstance(warning, dict):
                continue

            story.append(
                _paragraph(
                    f"{warning.get('path', 'Unknown')}: "
                    f"{warning.get('message', 'Analysis warning')}",
                    styles["SmallMuted"],
                )
            )

    if quality.get("skipped_python_files", 0):
        story.append(
            _paragraph(
                "Some Python files were skipped because of configured "
                "analysis limits. Results may not cover the entire repository.",
                styles["SmallMuted"],
            )
        )

    story.append(Spacer(1, 5 * mm))


def build_report(submission, analysis):
    buffer = BytesIO()

    summary = analysis.get("summary", {}) or {}
    evidence = analysis.get("evidence", []) or []
    questions = analysis.get("questions", []) or []

    complete = (
        _review_complete(analysis)
        and bool(submission.get("assessment"))
    )

    report_status = (
        "FINAL — EVALUATOR REVIEW COMPLETE"
        if complete
        else "PROVISIONAL — REVIEW PENDING"
    )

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
        name="SmallHeader",
        parent=styles["BodyText"],
        fontSize=6.5,
        leading=8,
        alignment=TA_LEFT,
        textColor=colors.HexColor("#1E293B"),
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
        Paragraph(
            "Evidence-Driven Project Evaluation Report",
            styles["Heading2"],
        ),
        Spacer(1, 5 * mm),
        Paragraph(_safe(report_status), styles["Heading3"]),
        Spacer(1, 4 * mm),
    ]

    # SUBMISSION METADATA
    metadata = [
        ["Intern", _paragraph(submission.get("intern_name", ""), styles["BodyText"])],
        ["Email", _paragraph(submission.get("email", ""), styles["BodyText"])],
        ["Project", _paragraph(submission.get("title", ""), styles["BodyText"])],
        ["Repository", _paragraph(submission.get("github_url", ""), styles["BodyText"])],
        ["Commit inspected", _paragraph(summary.get("commit_sha", "Not recorded"), styles["BodyText"])],
        ["Analysis time", _paragraph(analysis.get("analysed_at", "Not recorded"), styles["BodyText"])],
    ]

    meta_table = Table(
        metadata,
        colWidths=[38 * mm, 135 * mm],
    )

    meta_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EEF2F6")),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))

    story.extend([
        meta_table,
        Spacer(1, 6 * mm),
    ])

    # INSPECTION OVERVIEW
    story.append(
        Paragraph("Inspection Overview", styles["Heading2"])
    )

    languages = summary.get("languages_detected", [])
    if not isinstance(languages, list):
        languages = []

    overview_rows = [
        ["Files inspected", str(summary.get("files_inspected", 0))],
        ["Python functions", str(summary.get("python_functions", 0))],
        ["Python classes", str(summary.get("python_classes", 0))],
        ["Inspection complete", str(summary.get("inspection_complete", False))],
        ["Evidence method", str(summary.get("evidence_method", "Not recorded"))],
        ["Detected languages", ", ".join(str(language) for language in languages)],
    ]

    overview_table = Table(
        overview_rows,
        colWidths=[48 * mm, 125 * mm],
    )

    overview_table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))

    story.extend([
        overview_table,
        Spacer(1, 5 * mm),
    ])

    warnings = summary.get("inspection_warnings", [])

    if warnings:
        story.append(
            Paragraph("Inspection Warnings", styles["Heading3"])
        )

        for warning in warnings[:20]:
            story.append(
                _paragraph(
                    "• " + str(warning),
                    styles["SmallMuted"],
                )
            )

        story.append(Spacer(1, 3 * mm))

    # CODE QUALITY ANALYSIS
    _add_code_quality_section(story, analysis, styles)

    # EVIDENCE AND EVALUATOR DECISIONS
    story.append(
        Paragraph(
            "Evidence and Evaluator Decisions",
            styles["Heading2"],
        )
    )

    evidence_rows = [[
        _paragraph("Criterion", styles["SmallHeader"]),
        _paragraph("System Finding", styles["SmallHeader"]),
        _paragraph("Evaluator Decision", styles["SmallHeader"]),
        _paragraph("Evidence References", styles["SmallHeader"]),
    ]]

    for item in evidence:
        source_text = []

        for source in item.get("sources", [])[:5]:
            if not isinstance(source, dict):
                continue

            path = source.get("path", "Unknown path")
            start = source.get("line_start")
            end = source.get("line_end")

            location = str(path)

            if start is not None:
                location += f":{start}"

                if end and end != start:
                    location += f"–{end}"

            source_text.append(location)

        evidence_rows.append([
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
            _paragraph(
                "\n".join(source_text) or "No direct reference",
                styles["SmallCell"],
            ),
        ])

    if len(evidence_rows) > 1:
        evidence_table = Table(
            evidence_rows,
            colWidths=[37 * mm, 48 * mm, 43 * mm, 45 * mm],
            repeatRows=1,
            hAlign="LEFT",
        )

        evidence_table.setStyle(_table_style())

        story.extend([
            evidence_table,
            Spacer(1, 5 * mm),
        ])
    else:
        story.append(
            _paragraph(
                "No evidence items are available.",
                styles["SmallMuted"],
            )
        )

    # TECHNICAL QUESTIONS
    if questions:
        story.append(
            Paragraph("Technical Questions", styles["Heading2"])
        )

        for question in questions:
            state = (
                "Approved"
                if question.get("approved")
                else "Not approved"
            )

            story.append(
                _paragraph(
                    f"{question.get('type', 'Question')} — {state}",
                    styles["Heading4"],
                )
            )

            story.append(
                _paragraph(
                    question.get("question", ""),
                    styles["BodyText"],
                )
            )

            story.append(Spacer(1, 2 * mm))

    # LIVE CODE VIVA
    viva = submission.get("viva")

    if viva and viva.get("rating"):
        story.append(
            Paragraph("Live Code Viva", styles["Heading2"])
        )

        viva_texts = [
            (
                f"{viva.get('path', '')}, "
                f"line {viva.get('line', '')}: "
                f"{viva.get('name', '')}"
            ),
            viva.get("code", ""),
            viva.get("question", ""),
            (
                f"Rating {viva.get('rating')} of 4. "
                f"{viva.get('note', '')} "
                f"(recorded by {viva.get('by', '')})"
            ),
        ]

        for text in viva_texts:
            story.append(
                _paragraph(text, styles["BodyText"])
            )

    # FINAL ASSESSMENT
    final = submission.get("assessment")

    if final:
        def line(text):
            story.append(
                _paragraph(text, styles["BodyText"])
            )

        story.append(
            Paragraph("Student Answers", styles["Heading2"])
        )

        answer_reviews = final.get("answer_reviews", {}) or {}

        for item in submission.get("student_answers", []):
            verdict = answer_reviews.get(
                item.get("question_id"),
                {},
            )

            line(f"Question: {item.get('question', '')}")
            line(f"Answer: {item.get('answer', '')}")

            line(
                f"{verdict.get('decision', '')}: "
                f"{verdict.get('note', '')}"
            )

        story.append(
            Paragraph(
                "Competency Rubric (1-4)",
                styles["Heading2"],
            )
        )

        for key, row in (final.get("rubric") or {}).items():
            line(
                f"{key.replace('_', ' ').title()}: "
                f"{row.get('rating', '')}. "
                f"{row.get('rationale', '')}"
            )

        for name, row in (final.get("criteria") or {}).items():
            line(
                f"Cohort criterion, {name}: "
                f"{row.get('rating', '')} of 4. "
                f"{row.get('rationale', '')}"
            )

        if final.get("weighted_score") is not None:
            line(
                f"Weighted score: {final['weighted_score']} of 4"
            )

        contrib = submission.get("contributions")

        if contrib:
            line(
                f"Commits by {contrib.get('username', '')}: "
                f"{contrib.get('own', 0)} of the latest "
                f"{contrib.get('total', 0)}"
            )

        story.append(
            Paragraph("Final Decision", styles["Heading2"])
        )

        line(
            f"{final.get('recommendation', '')}. "
            f"{final.get('conclusion', '')}"
        )

        line(
            f"Finalised by {final.get('finalized_by', '')} "
            f"on {final.get('finalized_at', '')}"
        )

    # LIMITATIONS AND INTERPRETATION
    story.append(
        Paragraph(
            "Limitations and Interpretation",
            styles["Heading2"],
        )
    )

    story.append(
        _paragraph(
            summary.get(
                "limitations",
                "Static indicators are decision support and require "
                "human verification.",
            ),
            styles["BodyText"],
        )
    )

    story.append(Spacer(1, 3 * mm))

    story.append(
        _paragraph(
            "This report does not establish authorship, individual "
            "contribution, runtime correctness, successful test "
            "execution, security certification, or student competence. "
            "Complexity and maintainability indicators are static "
            "heuristics, not definitive measures of software quality. "
            "The evaluator is responsible for verifying claims and "
            "making the final decision.",
            styles["Italic"],
        )
    )

    document.build(story)

    return buffer.getvalue()
