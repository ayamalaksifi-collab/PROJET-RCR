
import json
from pathlib import Path

source = Path("results/gold2_apres/hybrid_retrieval_evaluation.json")

with source.open(encoding="utf-8") as f:
    data = json.load(f)

print("Fichier chargé :", source)
print("Nombre de questions :", len(data["questions"]))

for q in data["questions"]:
    if q["question_id"] in ["Q03", "Q05"]:
        print("\n", q["question_id"], "-", q["question"])
        print("Gold :", q["expected_retrieval_chunk_ids"])
        print("Résultats disponibles :", list(q.keys()))

print("\nDiagnostic terminé. Aucun fichier original modifié.")
