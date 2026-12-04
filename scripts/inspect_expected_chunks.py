
import json
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent

TARGET_IDS = [
    "RET-RCP-M002-IBUPROFENE_ALMUS_400_MG_COMPRIME_PEL-031c955ce5-023-01-01",
    "RET-RCP-M005-NAPROXENE_SODIQUE_ARROW_550_MG_COMPR-d417fa88f4-008-01-03",
    "RET-RCP-M012-NEFOPAM_ARROW_20_MG_SUR_2_ML_SOLUTIO-b62babebb4-008-01-01",
    "RET-RCP-M002-IBUPROFENE_ALMUS_400_MG_COMPRIME_PEL-031c955ce5-008-01-04",
    "RET-RCP-M003-DICLOFENAC_ARROW_50_MG_COMPRIME_GAST-12737ae3c9-008-01-05",
    "RET-RCP-M008-PIROXICAM_BIOGARAN_20_MG_GELULE_RCP-5cb65d005a-008-02-02",
]

FILES = [
    PROJECT / "data/processed/retrieval_chunks.jsonl",
    PROJECT / "data/indexes/clinical_embedding_metadata.jsonl",
]

def find_id(obj, target):
    if isinstance(obj, dict):
        if target in [str(v) for v in obj.values()]:
            return True
        return any(find_id(v, target) for v in obj.values())
    if isinstance(obj, list):
        return any(find_id(v, target) for v in obj)
    if isinstance(obj, str):
        return target in obj
    return False

for file_path in FILES:
    print("\n" + "=" * 90)
    print("FILE:", file_path.relative_to(PROJECT))
    print("=" * 90)

    if not file_path.exists():
        print("FILE NOT FOUND")
        continue

    found = set()

    with file_path.open("r", encoding="utf-8") as f:
        for line_number, line in enumerate(f, start=1):
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue

            for target in TARGET_IDS:
                if find_id(record, target):
                    found.add(target)
                    print(f"\n--- FOUND at line {line_number} ---")
                    print(json.dumps(record, indent=2, ensure_ascii=False))

    print("\nFOUND:", len(found), "/", len(TARGET_IDS))
    print("MISSING:")
    for target in TARGET_IDS:
        if target not in found:
            print("-", target)
