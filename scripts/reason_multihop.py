"""Raisonnement à plusieurs sauts sur le graphe, avec règles explicites."""
from __future__ import annotations

import argparse
import json

import run_graph_reasoning as rg

OUT = rg.PROJECT_DIR / "data" / "reasoning" / "multihop_results.json"

# Table manuelle substance -> termes de classe (à vérifier sur la rubrique 4.5 des RCP).
# Clés sans accents, en minuscules.
SUBSTANCE_CLASSES = {
    "warfarine": ["anticoagulants oraux", "antivitamines k"],
    "acenocoumarol": ["anticoagulants oraux", "antivitamines k"],
    "fluindione": ["anticoagulants oraux", "antivitamines k"],
    "diclofenac": ["autres ains"],
    "naproxene": ["autres ains"],
    "ketoprofene": ["autres ains"],
    "piroxicam": ["autres ains"],
    "ibuprofene": ["autres ains"],
    "aspirine": ["acide acetylsalicylique", "antiagregants plaquettaires"],
    "acide acetylsalicylique": ["acide acetylsalicylique", "antiagregants plaquettaires"],
    "clopidogrel": ["antiagregants plaquettaires"],
    "furosemide": ["diuretiques"],
    "hydrochlorothiazide": ["diuretiques"],
    "spironolactone": ["diuretiques"],
    "losartan": ["angiotensine ii"],
    "valsartan": ["angiotensine ii"],
    "bisoprolol": ["beta-bloquants"],
    "atenolol": ["beta-bloquants"],
    "ciclosporine": ["ciclosporine"],
    "tacrolimus": ["tacrolimus"],
}

RULES = [
    {"id": "R1", "nom": "identification_medicament",
     "condition": "la question contient au moins un DCI/alias connu ; le premier cité est le médicament principal A",
     "conclusion": "A fixé ; sinon abstention (uncertain_medicine)"},
    {"id": "R2", "nom": "intention_interaction",
     "condition": "un seul mot-clé d'intention, et c'est une interaction (associer, association, interaction...)",
     "conclusion": "appliquer la chaîne R3 -> R4 ; sinon déléguer à la règle mono-saut de rules.json"},
    {"id": "R3", "nom": "substance_vers_classe",
     "condition": "une substance B (différente de A) est citée ; B figure dans la table SUBSTANCE_CLASSES ou est un médicament connu",
     "conclusion": "B appartient aux termes de classe C(B) ; sans B : abstention (no_second_substance)"},
    {"id": "R4", "nom": "classe_vers_interaction",
     "condition": "A a une relation interacts_with vers un terme dont le libellé contient un terme de C(B)",
     "conclusion": "interaction documentée entre A et la classe de B, avec passages RCP comme preuve"},
    {"id": "R5", "nom": "abstention_sans_preuve",
     "condition": "aucune relation correspondante dans le graphe",
     "conclusion": "abstention : « non documenté dans le graphe » (ce n'est PAS une absence d'interaction)"},
        {"id": "R6", "nom": "abstention_couverture_manquante",
     "condition": "A n'a aucune relation interacts_with dans le graphe",
     "conclusion": "abstention explicite : couverture insuffisante (14/40 médicaments concernés), à ne pas lire comme « sans interaction »"},
]

TESTS = [
    {"id": "M01", "question": "Peut-on associer l'ibuprofène et la warfarine ?", "expected_status": "evidence_found_multihop", "expected_term": "anticoagulants oraux"},
    {"id": "M02", "question": "Peut-on associer l'ibuprofène et le diclofénac ?", "expected_status": "evidence_found_multihop", "expected_term": "autres ains"},
    {"id": "M03", "question": "Peut-on associer l'ibuprofène et le furosémide ?", "expected_status": "evidence_found_multihop", "expected_term": "diuretiques"},
    {"id": "M04", "question": "Y a-t-il une interaction entre l'ibuprofène et l'aspirine ?", "expected_status": "evidence_found_multihop", "expected_term": "acide acetylsalicylique"},
    {"id": "M05", "question": "Peut-on associer l'ibuprofène et le losartan ?", "expected_status": "evidence_found_multihop", "expected_term": "angiotensine ii"},
    {"id": "M06", "question": "Peut-on associer l'ibuprofène et le bisoprolol ?", "expected_status": "evidence_found_multihop", "expected_term": "beta-bloquants"},
    {"id": "M07", "question": "L'ibuprofène est-il contre-indiqué pendant la grossesse ?", "expected_status": "evidence_found", "expected_term": None},
    {"id": "M08", "question": "Ce médicament est-il interdit pendant la grossesse ?", "expected_status": "uncertain_medicine", "expected_term": None},
    {"id": "M09", "question": "Peut-on associer l'ibuprofène et le xylophène ?", "expected_status": "no_second_substance", "expected_term": None},
    {"id": "M10", "question": "Quels sont les effets indésirables de l'ibuprofène ?", "expected_status": "no_graph_evidence", "expected_term": None},
    {"id": "N01", "question": "Peut-on associer le diclofénac et la warfarine ?", "expected_status": "evidence_found_multihop", "expected_term": "anticoagulants"},
    {"id": "N02", "question": "Peut-on associer le naproxène et le furosémide ?", "expected_status": "evidence_found_multihop", "expected_term": "diuretiques"},
    {"id": "N03", "question": "Peut-on associer le tramadol et la warfarine ?", "expected_status": "evidence_found_multihop", "expected_term": "anticoagulants"},
    {"id": "N04", "question": "Peut-on associer le paracétamol et la warfarine ?", "expected_status": "evidence_found_multihop", "expected_term": "antivitamines"},
    {"id": "N05", "question": "Peut-on associer le piroxicam et le clopidogrel ?", "expected_status": "evidence_found_multihop", "expected_term": "antiagregants"},
    {"id": "N06", "question": "Peut-on associer l'amoxicilline et le bisoprolol ?", "expected_status": "no_interaction_edge", "expected_term": None},
]

def norm2(text: str) -> str:
    return rg.normalize(text).replace("’", "'")


def ordered_medicines(question, medicines):
    qn = rg.normalize(question)
    found = rg.medicine_matches(question, medicines)
    return sorted(found, key=lambda m: qn.find(rg.normalize(m["matched_alias"])))


def reason_interaction(question, medicines, nodes, edges):
    trace = []
    meds = ordered_medicines(question, medicines)
    trace.append({"regle": "R1", "medicaments": [m["standardized_dci"] for m in meds]})
    if not meds:
        return {"status": "uncertain_medicine", "message": "Aucun médicament identifié.", "trace": trace}
    A = meds[0]
    excluded = {rg.normalize(A["standardized_dci"]), rg.normalize(A["matched_alias"])}

    qn = norm2(question)
    subs = []
    for name, terms in SUBSTANCE_CLASSES.items():
        if name not in excluded and rg.contains_phrase(qn, name):
            subs.append((name, [name] + terms, "table_classes"))
    for m in meds[1:]:
        key = rg.normalize(m["standardized_dci"])
        if key not in {s[0] for s in subs}:
            subs.append((key, [key], "dci_medicament"))
    trace.append({"regle": "R3", "substances_B": [{"nom": s[0], "termes": s[1], "source": s[2]} for s in subs]})
    if not subs:
        return {"status": "no_second_substance", "medicine": A,
                "message": "Aucune seconde substance reconnue : abstention.", "trace": trace}

    a_edges = [e for e in edges if e["subject_id"] == f"med:{A['medicine_id']}"
               and e["predicate"] == "interacts_with" and e["object_id"] in nodes]
    trace.append({"regle": "R4", "interactions_de_A_dans_le_graphe": len(a_edges)})
    if not a_edges:
        return {"status": "no_interaction_data_for_medicine", "medicine": A,
                "message": "Aucune relation d'interaction extraite pour ce médicament : couverture insuffisante du graphe, aucune conclusion possible.",
                "trace": trace}
    hits = []
    for name, terms, source in subs:
        for e in a_edges:
            label = nodes[e["object_id"]]["label"]
            matched = [t for t in terms if t in norm2(label)]
            if matched:
                ev = e.get("evidence") or (e.get("properties") or {}).get("evidence") or []
                hits.append({
                    "substance_B": name,
                    "termes_de_classe_utilises": terms[1:],
                    "chaine": f"{name} -> classe/terme '{label}' <- (interacts_with) med:{A['medicine_id']} ({A['standardized_dci']})",
                    "object_label": label,
                    "edge_id": e.get("edge_id"),
                    "passages": sorted({r.get("evidence_passage_id") for r in ev if r.get("evidence_passage_id")}),
                })
    if not hits:
        return {"status": "no_interaction_edge", "medicine": A,
                "message": "Non documenté dans le graphe (≠ absence d'interaction).", "trace": trace}
    return {"status": "evidence_found_multihop", "medicine": A, "hits": hits, "trace": trace}


def reason_any(question, rules_config, medicines, nodes, edges, passages):
    intents = rg.intent_matches(question, rules_config["intent_rules"])
    if len(intents) == 1 and intents[0]["intent"] == "interaction":
        return reason_interaction(question, medicines, nodes, edges)
    return rg.reason(question, rules_config, medicines, nodes, edges, passages)


def check(test, outcome):
    if outcome["status"] != test["expected_status"]:
        return False
    if test["expected_term"]:
        return any(test["expected_term"] in norm2(h["object_label"]) for h in outcome.get("hits", []))
    return True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--rules", action="store_true", help="Afficher la liste des règles")
    parser.add_argument("--question")
    args = parser.parse_args()

    if args.rules:
        for r in RULES:
            print(f'{r["id"]} {r["nom"]}\n   SI  {r["condition"]}\n   ALORS {r["conclusion"]}\n')
        return

    rules_config = rg.read_json(rg.RULES_FILE)
    medicines = rg.read_json(rg.MEDICINES_FILE)["records"]
    nodes = {n["id"]: n for n in rg.read_jsonl(rg.NODES_FILE)}
    edges = rg.read_jsonl(rg.EDGES_FILE)
    passages = {p["passage_id"]: p for p in rg.read_jsonl(rg.PASSAGES_FILE)}

    if args.question:
        print(json.dumps(reason_any(args.question, rules_config, medicines, nodes, edges, passages),
                         ensure_ascii=False, indent=2))
        return

    results, ok = [], 0
    for t in TESTS:
        out = reason_any(t["question"], rules_config, medicines, nodes, edges, passages)
        good = check(t, out)
        ok += good
        results.append({**t, "outcome": out, "ok": good})
        print(f'{t["id"]} | attendu {t["expected_status"]:26s} | obtenu {out["status"]:26s} | {"OK" if good else "ECHEC"}')
    abst = [r for r in results if r["expected_status"] in ("uncertain_medicine", "no_second_substance", "no_graph_evidence", "no_interaction_edge")]
    print(f"\nScore : {ok}/{len(TESTS)} | abstentions correctes : {sum(r['ok'] for r in abst)}/{len(abst)}")
    OUT.write_text(json.dumps({"rules": RULES, "results": results}, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Sauvegardé :", OUT)


if __name__ == "__main__":
    main()