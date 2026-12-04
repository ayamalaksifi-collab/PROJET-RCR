"""Construit le registre des sources du projet (une ligne par document).

Sorties (dans data/sources/) :
  - registre_documents.csv : une ligne par PDF de Pharmeazor/documents/<médicament>/raw
  - registre_sources.csv   : une ligne par source (nb de documents calculé)
  - pdf_scannes.csv        : PDF sans couche texte (scannés) + décision

Ce que le script remplit seul : médicament, fichier, type, pages, md5,
couche texte, date de collecte (1er commit Git), source *proposée*.
Ce que TOI tu dois vérifier / compléter : colonnes `a_verifier`,
`url_document`, `date_document`, `statut` des scannés.
"""

import csv
import hashlib
import json
import subprocess
from datetime import date, datetime
from pathlib import Path

from pypdf import PdfReader

PROJECT_DIR = Path(__file__).resolve().parent.parent
DOCS_DIR = PROJECT_DIR / "Pharmeazor" / "documents"
OUT_DIR = PROJECT_DIR / "data" / "sources"
OLD_REGISTRY = OUT_DIR / "source_registry.json"

# Sources "par règle". Corrige l'URL / officielle si ton enseignant a donné autre chose.
SOURCES = {
    "SRC_ANPP": {
        "nom": "ANPP - RCP (Algérie)",
        "officielle": "oui",
        "url": "https://rcp.anpp.dz/",
    },
    "SRC_DAILYMED": {
        "nom": "DailyMed - NIH/NLM (USA)",
        "officielle": "oui",
        "url": "https://dailymed.nlm.nih.gov/",
    },
    "SRC_BDPM": {
        "nom": "Base de données publique des médicaments (France)",
        "officielle": "oui",
        "url": "https://base-donnees-publique.medicaments.gouv.fr/",
    },
    "SRC_SG": {
        "nom": "National Drug Formulary Singapore",
        "officielle": "à vérifier",
        "url": "",  # à compléter avec le lien exact que tu as utilisé
    },
    "SRC_AUTRE": {
        "nom": "Source à identifier",
        "officielle": "à vérifier",
        "url": "",
    },
}
METHODE_COLLECTE = "main"  # téléchargement manuel (la politique du projet interdit l'automatique)


def md5_of(path: Path) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def is_us(n: str) -> bool:
    return "_us_" in n or " usa" in n or "dailymed" in n or "prescribing" in n or n.startswith("label")


def doc_type(name: str) -> str:
    n = name.lower()
    if "notice" in n:
        return "Notice patient"
    if "fiche" in n:
        return "Fiche info"
    if is_us(n):
        return "Prescribing information (US)"
    if "leaflet" in n:
        return "Notice patient (leaflet)"
    if "rcp" in n or "resume" in n or "résumé" in n:
        return "RCP"
    return "Autre"


def guess_source(name: str, md5: str, known: dict) -> tuple[str, str]:
    """Retourne (source_id, a_verifier)."""
    if md5 in known:                       # déjà dans l'ancien registre
        return known[md5], "non"
    n = name.lower()
    if n.rstrip(".pdf").isdigit():          # ex. 2702.pdf  -> ANPP
        return "SRC_ANPP", "oui"
    if is_us(n):
        return "SRC_DAILYMED", "oui"
    if "singapore" in n:
        return "SRC_SG", "oui"
    if "leaflet" in n:                      # notice en anglais, origine inconnue
        return "SRC_AUTRE", "oui"
    return "SRC_BDPM", "oui"               # hypothèse : à confirmer fichier par fichier


def pdf_info(path: Path) -> tuple[int, str]:
    """(nb de pages, 'oui'/'non' pour la couche texte)."""
    try:
        reader = PdfReader(str(path))
        pages = len(reader.pages)
        chars = 0
        for page in reader.pages[:3]:
            chars += len((page.extract_text() or "").strip())
        return pages, "oui" if chars >= 200 else "non"
    except Exception:
        return 0, "erreur"


def git_first_date(path: Path) -> str:
    """Date du premier commit qui a ajouté le fichier, sinon date de modification."""
    try:
        out = subprocess.run(
            ["git", "-c", "core.quotepath=off", "log", "--diff-filter=A",
             "--format=%as", "--", str(path.relative_to(PROJECT_DIR))],
            cwd=PROJECT_DIR, capture_output=True, text=True, encoding="utf-8",
        ).stdout.split()
        if out:
            return out[-1]
    except Exception:
        pass
    return datetime.fromtimestamp(path.stat().st_mtime).date().isoformat()


def load_known_md5() -> dict:
    if not OLD_REGISTRY.exists():
        return {}
    data = json.loads(OLD_REGISTRY.read_text(encoding="utf-8"))
    known = {}
    for src in data.get("sources", []):
        for f in src.get("files", []):
            if f.get("md5") and src["source_id"] == "SRC002":
                known[f["md5"]] = "SRC_ANPP"
    return known


def main() -> None:
    known = load_known_md5()
    rows = []
    for med_dir in sorted(p for p in DOCS_DIR.iterdir() if p.is_dir()):
        # certains dossiers s'appellent Raw (majuscule) : on accepte les deux
        raw_dirs = [d for d in med_dir.iterdir() if d.is_dir() and d.name.lower() == "raw"]
        for raw in raw_dirs:
            for pdf in sorted(raw.glob("*.pdf")):
                md5 = md5_of(pdf)
                src_id, a_verifier = guess_source(pdf.name, md5, known)
                pages, texte = pdf_info(pdf)
                rows.append({
                    "doc_id": f"D{len(rows) + 1:03d}",
                    "medicament": med_dir.name,
                    "fichier": pdf.name,
                    "type_document": "RCP" if md5 in known else doc_type(pdf.name),
                    "source_id": src_id,
                    "source": SOURCES[src_id]["nom"],
                    "officielle": SOURCES[src_id]["officielle"],
                    "url_source": SOURCES[src_id]["url"],
                    "url_document": "",          # à remplir si tu as le lien exact
                    "date_collecte": git_first_date(pdf),
                    "date_document": "",         # date écrite dans le document (si connue)
                    "methode_collecte": METHODE_COLLECTE,
                    "methode_extraction": "script (extract_rcp_text.py)" if texte == "oui"
                                          else "PDF scanné - méthode à confirmer",
                    "pages": pages,
                    "couche_texte": texte,
                    "statut": "retenu" if texte == "oui" else "scanné - à décider",
                    "a_verifier": a_verifier,
                    "md5": md5,
                    "chemin": str(pdf.relative_to(PROJECT_DIR)).replace("\\", "/"),
                })

    OUT_DIR.mkdir(parents=True, exist_ok=True)

    def write(name: str, data: list[dict]) -> None:
        with open(OUT_DIR / name, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=list(data[0].keys()))
            w.writeheader()
            w.writerows(data)

    write("registre_documents.csv", rows)

    per_source = []
    for sid, s in SOURCES.items():
        mine = [r for r in rows if r["source_id"] == sid]
        if not mine:
            continue
        per_source.append({
            "source_id": sid,
            "source": s["nom"],
            "officielle": s["officielle"],
            "url": s["url"],
            "methode_collecte": METHODE_COLLECTE,
            "nb_documents": len(mine),
            "nb_medicaments": len({r["medicament"] for r in mine}),
            "premiere_collecte": min(r["date_collecte"] for r in mine),
            "derniere_collecte": max(r["date_collecte"] for r in mine),
        })
    write("registre_sources.csv", per_source)

    scans = [r for r in rows if r["couche_texte"] != "oui"]
    if scans:
        write("pdf_scannes.csv", [
            {k: r[k] for k in ("doc_id", "medicament", "fichier", "source", "pages",
                               "couche_texte", "statut", "chemin")}
            for r in scans
        ])

    meds = {r["medicament"] for r in rows}
    print(f"{len(rows)} documents | {len(meds)} médicaments | {len(scans)} PDF scannés")
    for s in per_source:
        print(f"  {s['source_id']:13s} {s['nb_documents']:3d} documents  ({s['source']})")
    print(f"Fichiers écrits dans {OUT_DIR}  (généré le {date.today()})")


if __name__ == "__main__":
    main()