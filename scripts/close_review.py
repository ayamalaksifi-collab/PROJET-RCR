"""Ferme la file de revue du graphe et chiffre l'extraction clinique.

A placer dans scripts/ puis lancer depuis la racine du depot :

    py scripts/close_review_queue.py            # chiffrage + cloture (fichiers NOUVEAUX)
    py scripts/close_review_queue.py --dry-run  # affiche seulement les chiffres

Ce script ne modifie JAMAIS nodes.jsonl, edges.jsonl, review_queue.jsonl ni
graph_metadata.json. Il ecrit :

  data/knowledge_graph/review_queue_closed.jsonl         les 162 cas avec disposition
  data/knowledge_graph/proposed_clinical_edges.jsonl     relations proposees (non verifiees)
  results/extraction_figures.json / .md                  chiffres de l'extraction

Dispositions (aucune ne vaut "verifie par un humain") :
  closed_duplicate                    meme medicament + meme texte qu'un autre cas
  closed_not_a_relation               tableau de posologie, pas une contre-indication
  closed_split_pending_validation     texte decoupe en relations proposees, a valider
  closed_not_promoted                 non promu au graphe ; le passage reste
                                      retrouvable par le RAG (liste dans 'gaps')
"""
import argparse
import collections
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

KG = Path("data/knowledge_graph")
RESULTS = Path("results")
CLINICAL = ("has_contraindication", "has_indication", "interacts_with")
N_MEDICINES = 40

def read_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def write_jsonl(path, rows):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
def norm(text):
    return re.sub(r"\s+", " ", text.replace("’", "'")).strip().lower()


PAGE_HEADER = re.compile(r"RCP\s*[—-].*?Page\s+\d+\s+of\s+\d+\s*(\(ANSM\))?", re.I)
INTRO = re.compile(
    r"^(ce m[ée]dicament ne doit\s+(?:jamais\s+|g[ée]n[ée]ralement\s+)?(?:pas\s+)?[êe]tre\s+utilis[ée]e?"
    r"(?:\s+(?:dans les (?:cas|situations) suivante?s?|en cas de))?\s*:?|"
    r"les comprim[ée]s .*? ne doivent pas [êe]tre utilis[ée]s\s*:)",
    re.I,
)

SPLIT = re.compile(r";|\.\s+(?=[A-ZÉÈÀÂÎÔ])|\s[+•*°]\s|,\s(?=(?:een|echez|e)\s)", re.I)


def split_candidates(text):
    text = PAGE_HEADER.sub(" ", text)
    text = INTRO.sub("", text.strip()).strip(" «\"-+•*°")
    parts = []
    for p in SPLIT.split(text):
        p = re.sub(r"^(een|echez|e)\s+(?=\S)", "", p.strip(" .,:«»\"-+•*°"), flags=re.I)
        if len(p) >= 8:
            parts.append(p)
    return parts
def figures(nodes, edges, queue, closed=None):
    meds = {f"M{i:03d}" for i in range(1, N_MEDICINES + 1)}
    clin = [e for e in edges if e["predicate"] in CLINICAL]
    out = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "nodes_total": len(nodes),
        "edges_total": len(edges),
        "node_types": dict(collections.Counter(n.get("type") or n.get("node_type") for n in nodes)),
        "clinical_edges_total": len(clin),
        "clinical_edges_by_type": dict(collections.Counter(e["predicate"] for e in clin)),
        "clinical_edges_verification": dict(
            collections.Counter(e["verification_status"] for e in clin)
        ),
        "queue_total": len(queue),
        "queue_by_reason": dict(collections.Counter(q["reason"] for q in queue)),
        "queue_unique_texts": len({(q["medicine_id"], q["relation_type"], norm(q["candidate_text"])) for q in queue}),
        "coverage": {},
    }
    for rel in CLINICAL:
        have = {e["subject_id"].replace("med:", "") for e in edges if e["predicate"] == rel}
        inq = {q["medicine_id"] for q in queue if q["relation_type"] == rel}
        out["coverage"][rel] = {
            "edges": sum(1 for e in clin if e["predicate"] == rel),
            "medicines_with_edges": len(have),
            "medicines_in_queue": len(inq),
            "queue_items": sum(1 for q in queue if q["relation_type"] == rel),
            "medicines_with_neither": sorted(meds - have - inq),
        }
    if closed is not None:
        out["closure"] = {
            "by_disposition": dict(collections.Counter(c["disposition"] for c in closed)),
            "by_disposition_and_relation": {
                f"{d}|{r}": n
                for (d, r), n in collections.Counter(
                    (c["disposition"], c["relation_type"]) for c in closed
                ).items()
            },
            "still_open": sum(1 for c in closed if not c["review_status"].startswith("closed")),
        }
    return out


def to_markdown(f):
    L = ["# Chiffres de l'extraction clinique", "", f"Genere le {f['generated_at_utc']}", ""]
    L += ["| Type | Relations | Medicaments avec >=1 relation | Cas en file | Medicaments en file | Sans rien |",
          "|---|---:|---:|---:|---:|---:|"]
    for rel, c in f["coverage"].items():
        L.append(f"| `{rel}` | {c['edges']} | {c['medicines_with_edges']}/{N_MEDICINES} | "
                 f"{c['queue_items']} | {c['medicines_in_queue']} | {len(c['medicines_with_neither'])} |")
    L += ["", f"- Relations cliniques : **{f['clinical_edges_total']}** "
              f"(statuts : {f['clinical_edges_verification']})",
          f"- File de revue : **{f['queue_total']}** cas, dont {f['queue_unique_texts']} textes distincts",
          f"- Graphe : {f['nodes_total']} noeuds, {f['edges_total']} aretes", ""]
    L += ["## Motifs en file", ""] + [f"- `{k}` : {v}" for k, v in f["queue_by_reason"].items()]
    if "closure" in f:
        L += ["", "## Cloture", ""] + [f"- `{k}` : {v}" for k, v in f["closure"]["by_disposition"].items()]
        L.append(f"- Encore ouverts : **{f['closure']['still_open']}**")
    return "\n".join(L) + "\n"
def close_queue(queue):
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    closed, proposals = [], []
    first_seen = {}

    for q in queue:
        key = (q["medicine_id"], q["relation_type"], norm(q["candidate_text"]))
        rec = dict(q)
        rec["closed_at_utc"] = now
        rec["closed_by"] = "scripts/close_review_queue.py (automatique, non humain)"
        rec["human_verified"] = False
        text, rel, reason = q["candidate_text"], q["relation_type"], q["reason"]

        if key in first_seen:
            rec.update(disposition="closed_duplicate", review_status="closed_duplicate",
                       duplicate_of=first_seen[key],
                       note="Meme medicament, meme relation, meme texte qu'un cas deja traite.")
        else:
            first_seen[key] = q["review_id"]
            if text.lstrip().startswith("DFG") or (reason == "likely_dosage_table_or_fragment"
                                                    and "mg" in text and len(text) > 150):
                rec.update(disposition="closed_not_a_relation", review_status="closed_not_a_relation",
                           note="Tableau de posologie ; ce n'est pas une contre-indication.")
            elif rel == "has_contraindication" and reason in (
                    "no_clear_bullet_structure", "ends_with_unresolved_cross_reference"):
                parts = split_candidates(text)
                for i, p in enumerate(parts):
                    h = hashlib.sha1(f"{q['review_id']}|{i}|{p}".encode()).hexdigest()[:12]
                    proposals.append({
                        "proposal_id": f"prop:{h}",
                        "subject_id": f"med:{q['medicine_id']}",
                        "predicate": rel,
                        "relation_text": p,
                        "needs_cross_reference_check": bool(re.search(r"rubrique\s*$", p, re.I)),
                        "needs_manual_split": len(p) > 200,
                        "evidence": [{k: q[k] for k in ("evidence_passage_id", "source_document_id",
                                                        "source_pdf", "page_start", "page_end", "section")}],
                        "from_review_id": q["review_id"],
                        "verification_status": "extracted_not_manually_verified",
                    })
                rec.update(disposition="closed_split_pending_validation",
                           review_status="closed_split_pending_validation",
                           proposed_relations=len(parts),
                           note="Decoupe en relations proposees (proposed_clinical_edges.jsonl) ; "
                                "validation humaine requise avant insertion dans edges.jsonl.")
            else:
                rec.update(disposition="closed_not_promoted", review_status="closed_not_promoted",
                           note="Non promu au graphe (texte tronque, sans partenaire ou sans usage "
                                "precis). Le passage reste dans clinical_passages.jsonl et le RAG.")
        closed.append(rec)
    return closed, proposals


def gaps(closed, edges):
    """Medicaments dont une relation n'est couverte ni par une arete ni par une proposition."""
    have = collections.defaultdict(set)
    for e in edges:
        if e["predicate"] in CLINICAL:
            have[e["predicate"]].add(e["subject_id"].replace("med:", ""))
    for c in closed:
        if c["disposition"] == "closed_split_pending_validation":
            have[c["relation_type"]].add(c["medicine_id"])
    meds = {f"M{i:03d}" for i in range(1, N_MEDICINES + 1)}
    return {rel: sorted(meds - have[rel]) for rel in CLINICAL}
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="n'ecrit aucun fichier")
    ap.add_argument("--kg", default=str(KG))
    ap.add_argument("--results", default=str(RESULTS))
    a = ap.parse_args()
    kg, res = Path(a.kg), Path(a.results)

    nodes = read_jsonl(kg / "nodes.jsonl")
    edges = read_jsonl(kg / "edges.jsonl")
    queue = read_jsonl(kg / "review_queue.jsonl")

    closed, proposals = close_queue(queue)
    fig = figures(nodes, edges, queue, closed)
    fig["closure"]["proposed_relations"] = len(proposals)
    fig["closure"]["medicines_still_without_relation"] = gaps(closed, edges)

    print(to_markdown(fig))
    print(f"Relations proposees (a valider) : {len(proposals)}")
    for rel, meds in fig["closure"]["medicines_still_without_relation"].items():
        print(f"  {rel}: {len(meds)} medicaments sans aucune relation -> {', '.join(meds) or '-'}")

    if a.dry_run:
        return
    res.mkdir(parents=True, exist_ok=True)
    write_jsonl(kg / "review_queue_closed.jsonl", closed)
    write_jsonl(kg / "proposed_clinical_edges.jsonl", proposals)
    (res / "extraction_figures.json").write_text(
        json.dumps(fig, ensure_ascii=False, indent=2), encoding="utf-8")
    (res / "extraction_figures.md").write_text(to_markdown(fig), encoding="utf-8")
    print("\nEcrit :", kg / "review_queue_closed.jsonl", "|", kg / "proposed_clinical_edges.jsonl",
          "|", res / "extraction_figures.{json,md}")


if __name__ == "__main__":
    main()