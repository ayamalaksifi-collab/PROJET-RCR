import json
from pathlib import Path
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

BASE = Path(__file__).parent
rules = json.loads((BASE / "rules.json").read_text(encoding="utf-8"))
results = json.loads((BASE / "reasoning_results.json").read_text(encoding="utf-8"))
out = BASE / "week4_reasoning_results.pdf"
styles = getSampleStyleSheet()
title = ParagraphStyle("title", parent=styles["Title"], fontName="Helvetica-Bold", fontSize=18, leading=22, textColor=colors.HexColor("#1F4D78"), alignment=TA_CENTER, spaceAfter=5)
subtitle = ParagraphStyle("subtitle", parent=styles["Normal"], fontName="Helvetica-Oblique", fontSize=9, alignment=TA_CENTER, textColor=colors.HexColor("#595959"), spaceAfter=14)
h1 = ParagraphStyle("h1", parent=styles["Heading1"], fontName="Helvetica-Bold", fontSize=14, leading=17, textColor=colors.HexColor("#2E74B5"), spaceBefore=10, spaceAfter=6)
body = ParagraphStyle("body", parent=styles["BodyText"], fontName="Helvetica", fontSize=8.7, leading=11.3, spaceAfter=5)
small = ParagraphStyle("small", parent=body, fontSize=7.2, leading=8.8)
story = [Paragraph("Semaine 4 — Raisonnement explicite sur le graphe", title), Paragraph("Pharmeazor | règles, trace de décision et tests reproductibles", subtitle), Paragraph("Corrections intégrées", h1), Paragraph("Le système applique désormais une cardinalité par intention : les questions cliniques simples exigent un médicament, tandis qu'une interaction accepte un médicament avec une substance/classe ou deux médicaments. L'intention interaction reçoit une priorité lorsque les indices explicites « avec », « associer » ou « prendre ensemble » sont présents. Le contexte est vérifié au niveau de la relation extraite (libellé ou métadonnées), jamais par une simple mention ailleurs dans le même passage RCP.", body)]
story += [Paragraph("Règles explicites", h1)]
for rule in rules["reasoning_rules"]:
    content = f"<b>{escape(rule['id'])} — {escape(rule['name'])}</b><br/>Conditions : {escape(' ; '.join(rule['conditions']))}<br/>Conclusion : {escape(rule['conclusion'])}<br/>État : {escape(rule['status'])}"
    story.append(Paragraph(content, body))
story += [Paragraph("Tests exécutés", h1)]
rows = [[Paragraph(x, small) for x in ["Test", "Question", "Résultat", "Règle", "Passages"]]]
for item in results["results"]:
    outcome = item["outcome"]; summary = outcome.get("evidence_summary", {})
    rows.append([Paragraph(escape(str(x)), small) for x in [item.get("test_id", ""), item["question"], outcome["status"], outcome.get("applied_rule", {}).get("id", "—"), str(summary.get("distinct_source_passages_found", 0))]])
t = Table(rows, colWidths=[.42*inch, 3.05*inch, 1.15*inch, .75*inch, .75*inch], repeatRows=1)
t.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#E8EEF5")),("GRID",(0,0),(-1,-1),.3,colors.HexColor("#B8C4D1")),("VALIGN",(0,0),(-1,-1),"TOP"),("LEFTPADDING",(0,0),(-1,-1),4),("RIGHTPADDING",(0,0),(-1,-1),4),("TOPPADDING",(0,0),(-1,-1),4),("BOTTOMPADDING",(0,0),(-1,-1),4)]))
story += [t, Spacer(1,10), Paragraph("Preuve de correction — R01", h1)]
r01 = next(item["outcome"] for item in results["results"] if item["test_id"] == "R01")
r01_targets = "; ".join(e["relation"]["object_label"] for e in r01.get("evidence", []))
story += [Paragraph("Question : L'ibuprofène est-il contre-indiqué pendant la grossesse ?", body), Paragraph(f"Résultat : {escape(r01['status'])}. Relation retenue : {escape(r01_targets)}. Les autres contre-indications présentes dans le même passage, par exemple insuffisance rénale ou asthme, sont rejetées car leur propre libellé ne correspond pas à la grossesse.", body), Paragraph("Preuve de correction — R07", h1)]
r07 = next(item["outcome"] for item in results["results"] if item["test_id"] == "R07")
story += [Paragraph("Question : Peut-on prendre de l'ibuprofène avec de la warfarine ?", body), Paragraph(f"Résultat : {escape(r07['status'])}. La règle appliquée est {escape(r07['applied_rule']['id'])} : l'indice « avec » donne priorité à l'interaction, plutôt qu'à la contre-indication. La cible retournée est uniquement la classe « Anticoagulants oraux » : elle est indiquée comme preuve de classe, et non comme une preuve spécifique à la warfarine. Les héparines et le lithium sont rejetés. Cette relation reste extracted_not_manually_verified : elle est une extraction sourcée à contrôler manuellement, pas un fait cliniquement validé.", body), Paragraph("Preuve de correction — R06", h1)]
r06 = next(item["outcome"] for item in results["results"] if item["test_id"] == "R06")
story += [Paragraph("Question : Peut-on associer l'amoxicilline et l'ibuprofène ?", body), Paragraph(f"Résultat : {escape(r06['status'])}. {escape(r06['message'])}", body), Paragraph("État de la chaîne multi-sauts", h1), Paragraph("La couche de classification est désormais présente pour les 40 médicaments : Medicine → DCI → TherapeuticClass, avec 40 arêtes belongs_to_class dérivées des codes ATC vérifiés. R004 reste non exécutable tant qu'une relation clinique explicitement classée au niveau de la classe (et non au niveau d'un médicament) n'est pas ajoutée et parcourue par le script. Le système ne prétend pas effectuer cette inférence avant cette étape.", body)]
SimpleDocTemplate(str(out), pagesize=letter, leftMargin=.75*inch, rightMargin=.75*inch, topMargin=.65*inch, bottomMargin=.65*inch).build(story)
print(out)
