"""Build the current Week 4 reasoning evidence report (DOCX)."""
import json
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor

BASE = Path(__file__).parent
rules = json.loads((BASE / "rules.json").read_text(encoding="utf-8"))
results = json.loads((BASE / "reasoning_results.json").read_text(encoding="utf-8"))
doc = Document()
section = doc.sections[0]
section.top_margin = section.bottom_margin = Inches(1)
section.left_margin = section.right_margin = Inches(1)

normal = doc.styles["Normal"]
normal.font.name = "Calibri"; normal.font.size = Pt(11)
normal.paragraph_format.space_after = Pt(6); normal.paragraph_format.line_spacing = 1.10
for name, size, before, after in [("Heading 1",16,16,8),("Heading 2",13,12,6)]:
    style=doc.styles[name]; style.font.name="Calibri"; style.font.size=Pt(size); style.font.bold=True
    style.font.color.rgb=RGBColor(46,116,181); style.paragraph_format.space_before=Pt(before); style.paragraph_format.space_after=Pt(after)

p=doc.add_paragraph(); p.alignment=WD_ALIGN_PARAGRAPH.CENTER
r=p.add_run("Semaine 4 - Raisonnement explicite sur le graphe"); r.bold=True; r.font.size=Pt(18); r.font.color.rgb=RGBColor(31,77,120)
p=doc.add_paragraph(); p.alignment=WD_ALIGN_PARAGRAPH.CENTER
r=p.add_run("Pharmeazor | regles, traces et tests reproductibles"); r.italic=True; r.font.size=Pt(9)

doc.add_heading("Resultat actuel", 1)
e=results["evaluation"]
doc.add_paragraph(f"Le routage par regles donne {e['k']}/{e['n']} sur ce jeu de 10 tests. Ce score mesure uniquement si la bonne regle et le bon comportement (resultat ou abstention) sont appliques; il ne prouve pas la verite clinique de toutes les relations.")
doc.add_paragraph("Le graphe contient 5 interactions de classe AINS ajoutees apres verification manuelle de la page 24 du Thesaurus ANSM des interactions medicamenteuses, version septembre 2023. Elles sont explicitement marquees class_level, pas comme des faits RCP specifiques a un medicament.")

doc.add_heading("Regles explicites", 1)
for rule in rules["reasoning_rules"]:
    if rule["id"] in {"R001","R002","R003","R004","R005","R006"}:
        p=doc.add_paragraph(); p.add_run(f"{rule['id']} - {rule['name']}. ").bold=True
        p.add_run("Conditions: " + "; ".join(rule["conditions"]) + ". Conclusion: " + rule["conclusion"])

doc.add_heading("Tests executes", 1)
table=doc.add_table(rows=1, cols=4); table.style="Table Grid"
for cell, value in zip(table.rows[0].cells,["Test","Question","Resultat","Regle"]): cell.text=value
for item in results["results"]:
    out=item["outcome"]; cells=table.add_row().cells
    vals=[item["test_id"],item["question"],out["status"],out.get("applied_rule",{}).get("id","")]
    for cell,value in zip(cells,vals): cell.text=str(value)

r09=next(x["outcome"] for x in results["results"] if x["test_id"]=="R09")
r10=next(x["outcome"] for x in results["results"] if x["test_id"]=="R10")
doc.add_heading("Preuve de chaine multi-sauts (R09)", 1)
path=" -> ".join(step["from"] + " [" + step["predicate"] + "] " + step["to"] for step in r09["evidence"][0]["multi_hop_path"])
doc.add_paragraph("Chemin execute: " + path)
ev=r09["evidence"][0]["evidence"][0]
doc.add_paragraph("Relation retournee: AINS -> Anticoagulants oraux. Niveau: association deconseillee. Portee: class_level. Source: " + ev["source_document_id"] + ", version " + ev["source_version"] + ", page PDF " + str(ev["page_start"]) + ".")
doc.add_paragraph("Extrait specifique a la relation: " + ev["relation_specific_excerpt"])

doc.add_heading("Preuve d'abstention (R10)", 1)
doc.add_paragraph("Resultat: " + r10["status"] + ". " + r10["message"])
doc.add_paragraph("Cette abstention est voulue: aucune relation ANSM de classe pertinente n'est ajoutee pour la classe de l'amoxicilline. Le systeme ne fabrique donc pas une interaction par analogie.")

doc.add_heading("Limites", 1)
doc.add_paragraph("Les relations RCP extraites automatiquement conservent le statut extracted_not_manually_verified. Les 5 relations ANSM ci-dessus sont une couche limitee, verifiee manuellement, et ne remplacent pas une validation clinique. Toute reponse finale devra conserver le passage, le document et la version de source.")
doc.save(BASE / "week4_reasoning_results.docx")
print(BASE / "week4_reasoning_results.docx")
