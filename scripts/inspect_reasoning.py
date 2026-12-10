import json
from collections import Counter

def jl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]

nodes = jl("data/knowledge_graph/nodes.jsonl")
edges = jl("data/knowledge_graph/edges.jsonl")
by_id = {n["id"]: n for n in nodes}

print("Clés d'un noeud :", list(nodes[0].keys()))
print("Clés d'une arête:", list(edges[0].keys()))
tk = next((k for k in ("type", "node_type", "kind") if k in nodes[0]), None)
print("Champ type      :", tk)
if tk:
    print("Types de noeuds :", dict(Counter(n[tk] for n in nodes)))
print("Prédicats       :", dict(Counter(e["predicate"] for e in edges)))

print("\nExemples interacts_with :")
shown = 0
for e in edges:
    if e["predicate"] == "interacts_with":
        o = by_id.get(e["object_id"], {})
        print("  ", e["subject_id"], "->", str(o.get("label"))[:90])
        shown += 1
        if shown >= 12:
            break

print("\nNoeuds dont le libellé contient ains / anticoag / classe :")
n = 0
for x in nodes:
    lab = str(x.get("label", "")).lower()
    if any(k in lab for k in ("ains", "anti-inflammatoires", "anticoag", "classe")):
        print("  ", x["id"], "|", str(x.get("label"))[:90])
        n += 1
        if n >= 10:
            break

print("\n=== rules.json (début) ===")
print(json.dumps(json.load(open("data/reasoning/rules.json", encoding="utf-8")),
                 ensure_ascii=False, indent=1)[:3000])

print("\n=== tests actuels ===")
for t in json.load(open("data/reasoning/reasoning_test_questions.json", encoding="utf-8")):
    print(" ", t)