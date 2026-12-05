#!/usr/bin/env python3
"""Create a readable PDF report for BM25, semantic and hybrid evaluation on Q01-Q25."""

from __future__ import annotations

import json
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


PROJECT_DIR = Path(__file__).resolve().parents[1]
INPUT_FILE = PROJECT_DIR / "results" / "hybrid_baseline_q01-q25.json"
OUTPUT_FILE = PROJECT_DIR / "results" / "hybrid_evaluation_q01-q25_readable.pdf"


def fonts() -> tuple[str, str]:
    regular = Path(r"C:\Windows\Fonts\arial.ttf")
    bold = Path(r"C:\Windows\Fonts\arialbd.ttf")
    if regular.exists() and bold.exists():
        pdfmetrics.registerFont(TTFont("EvalArial", str(regular)))
        pdfmetrics.registerFont(TTFont("EvalArialBold", str(bold)))
        return "EvalArial", "EvalArialBold"
    return "Helvetica", "Helvetica-Bold"


def esc(value: object) -> str:
    return str(value).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def compact(text: str, limit: int = 470) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit].rstrip() + "…"


def metric(method: dict) -> str:
    rank = method.get("first_relevant_rank")
    rank_text = str(rank) if rank else "—"
    return f"Hit@3: {method['hit_at_k']}<br/>Rang: {rank_text}<br/>MRR@3: {method['reciprocal_rank']:.3f}"


def footer(canvas, doc) -> None:
    canvas.saveState()
    canvas.setFont("EvalArial", 8)
    canvas.setFillColor(colors.HexColor("#666666"))
    canvas.drawString(1.55 * cm, 1.0 * cm, "Pharmeazor - BM25 / semantic / hybrid evaluation (Q01-Q25)")
    canvas.drawRightString(A4[0] - 1.55 * cm, 1.0 * cm, f"Page {doc.page}")
    canvas.restoreState()


def main() -> None:
    regular, bold = fonts()
    dataset = json.loads(INPUT_FILE.read_text(encoding="utf-8"))
    summary = dataset["summary"]
    questions = dataset["questions"]
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    doc = SimpleDocTemplate(
        str(OUTPUT_FILE), pagesize=A4,
        leftMargin=1.55 * cm, rightMargin=1.55 * cm,
        topMargin=1.5 * cm, bottomMargin=1.65 * cm,
        title="Hybrid retrieval evaluation Q01-Q25",
    )
    styles = getSampleStyleSheet()
    title = ParagraphStyle("title", parent=styles["Title"], fontName=bold, fontSize=18, leading=22, textColor=colors.HexColor("#2E74B5"), alignment=TA_LEFT, spaceAfter=4)
    subtitle = ParagraphStyle("subtitle", parent=styles["Normal"], fontName=regular, fontSize=9.5, leading=12, textColor=colors.HexColor("#555555"), spaceAfter=10)
    body = ParagraphStyle("body", parent=styles["Normal"], fontName=regular, fontSize=9.2, leading=11.5, spaceAfter=5)
    tiny = ParagraphStyle("tiny", parent=body, fontSize=7.8, leading=9.6)
    heading = ParagraphStyle("heading", parent=styles["Heading2"], fontName=bold, fontSize=12.5, leading=15, textColor=colors.HexColor("#2E74B5"), spaceAfter=5)
    label = ParagraphStyle("label", parent=body, fontName=bold, fontSize=8.5, leading=10, textColor=colors.HexColor("#1F4D78"))
    value = ParagraphStyle("value", parent=body, fontName=regular, fontSize=8.4, leading=10)

    story = [
        Paragraph("Evaluation of BM25, semantic, and hybrid retrieval", title),
        Paragraph("Question set Q01-Q25 - top-k = 3 - hybrid method: Reciprocal Rank Fusion (RRF)", subtitle),
        Paragraph(
            "Each method was tested on the same 25 manually labelled questions and filtered to the relevant medicine ID. "
            "A Hit@3 is scored when at least one predefined expected chunk appears in the top three. "
            "The detailed pages show the top three returned passages for all three methods.",
            body,
        ),
    ]
    aggregate = [
        [Paragraph("Method", label), Paragraph("Hit@3", label), Paragraph("MRR@3", label)],
        [Paragraph("BM25", value), Paragraph(f"{summary['bm25']['hit@3']:.1%}", value), Paragraph(f"{summary['bm25']['mrr@3']:.3f}", value)],
        [Paragraph("Semantic MiniLM", value), Paragraph(f"{summary['semantic']['hit@3']:.1%}", value), Paragraph(f"{summary['semantic']['mrr@3']:.3f}", value)],
        [Paragraph("Hybrid RRF", value), Paragraph(f"{summary['hybrid']['hit@3']:.1%}", value), Paragraph(f"{summary['hybrid']['mrr@3']:.3f}", value)],
    ]
    agg_table = Table(aggregate, colWidths=[7.0 * cm, 4.0 * cm, 4.0 * cm])
    agg_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8EEF5")),
        ("BACKGROUND", (0, 3), (-1, 3), colors.HexColor("#E2F0D9")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#B7C5D3")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 7), ("RIGHTPADDING", (0, 0), (-1, -1), 7),
    ]))
    story += [agg_table, Spacer(1, 10)]

    summary_rows = [[Paragraph("Q", label), Paragraph("Medicine", label), Paragraph("BM25", label), Paragraph("Semantic", label), Paragraph("Hybrid", label)]]
    for question in questions:
        def small_metric(name: str) -> Paragraph:
            method = question[name]
            rank = method.get("first_relevant_rank") or "—"
            return Paragraph(f"H{method['hit_at_k']} / r{rank} / {method['reciprocal_rank']:.2f}", tiny)
        medicine = question["bm25"]["top_results"][0].get("standardized_dci", question["medicine_id"]) if question["bm25"]["top_results"] else question["medicine_id"]
        summary_rows.append([
            Paragraph(question["question_id"], tiny), Paragraph(esc(medicine), tiny),
            small_metric("bm25"), small_metric("semantic"), small_metric("hybrid"),
        ])
    overview = Table(summary_rows, colWidths=[1.0 * cm, 4.2 * cm, 3.35 * cm, 3.35 * cm, 3.35 * cm], repeatRows=1)
    overview.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8EEF5")),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#C7D2DE")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
    ]))
    story += [Paragraph("Summary by question", heading), overview, PageBreak()]

    for idx, question in enumerate(questions):
        story.append(Paragraph(f"{question['question_id']} - {esc(question['medicine_id'])}", heading))
        story.append(Paragraph(f"<b>Question:</b> {esc(question['question'])}", body))
        expected = "<br/>".join(esc(chunk_id) for chunk_id in question["expected_retrieval_chunk_ids"])
        story.append(Paragraph(f"<b>Expected chunk ID(s):</b><br/>{expected}", tiny))

        metrics = Table([
            [Paragraph("BM25", label), Paragraph("Semantic MiniLM", label), Paragraph("Hybrid RRF", label)],
            [Paragraph(metric(question["bm25"]), value), Paragraph(metric(question["semantic"]), value), Paragraph(metric(question["hybrid"]), value)],
        ], colWidths=[5.0 * cm, 5.0 * cm, 5.0 * cm])
        metrics.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8EEF5")),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#B7C5D3")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ]))
        story += [Spacer(1, 3), metrics, Spacer(1, 6)]

        detail_rows = [[Paragraph("Method", label), Paragraph("Rank", label), Paragraph("Section / page", label), Paragraph("Retrieved passage", label)]]
        for method_key, method_label in (("bm25", "BM25"), ("semantic", "Semantic"), ("hybrid", "Hybrid RRF")):
            expected_set = set(question["expected_retrieval_chunk_ids"])
            for result in question[method_key]["top_results"]:
                is_expected = result["retrieval_chunk_id"] in expected_set
                prefix = "Yes " if is_expected else ""
                detail_rows.append([
                    Paragraph(method_label, tiny),
                    Paragraph(f"{prefix}{result['rank']}", tiny),
                    Paragraph(esc(f"{result.get('section', '—')} / p. {result.get('page_start', '?')}-{result.get('page_end', '?')}"), tiny),
                    Paragraph(esc(compact(result.get("text", ""))), tiny),
                ])
        details = Table(detail_rows, colWidths=[2.2 * cm, 1.0 * cm, 4.1 * cm, 8.0 * cm], repeatRows=1)
        style_commands = [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F2F4F7")),
            ("GRID", (0, 0), (-1, -1), 0.28, colors.HexColor("#CDD7E0")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ]
        for row_index in range(1, len(detail_rows)):
            if detail_rows[row_index][1].text.startswith("✓"):
                style_commands.append(("BACKGROUND", (0, row_index), (-1, row_index), colors.HexColor("#E2F0D9")))
        details.setStyle(TableStyle(style_commands))
        story.append(details)
        if idx < len(questions) - 1:
            story.append(PageBreak())

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    print(OUTPUT_FILE)


if __name__ == "__main__":
    main()
