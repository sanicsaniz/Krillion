#!/usr/bin/env python3
"""Build full answer sets for broad prompts from Wikidata (via the QLever mirror).

Every real answer to a broad prompt ("Name a bird" -> ~18,000 species), ordered most familiar first by how many
Wikipedias cover it. The game puts its hand-written answers on top and appends these after, so niche real answers
are accepted and score as rare.

    python3 tools/build_sets.py            # query + write sets/<slug>.json and sets/index.json
"""
import json, os, re, sys, time, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "sets")
ENDPOINT = "https://qlever.dev/api/wikidata"
CAP = 20000
PFX = """PREFIX wd: <http://www.wikidata.org/entity/>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>
PREFIX wikibase: <http://wikiba.se/ontology#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
"""

def query(where, tries=5):
    sparql = PFX + f"SELECT ?a ?l ?sl WHERE {{ {where} OPTIONAL {{ ?a wikibase:sitelinks ?sl }} }}"
    data = urllib.parse.urlencode({"query": sparql}).encode()
    for i in range(tries):
        req = urllib.request.Request(ENDPOINT, data=data, headers={"User-Agent": "ConstellationSetBuilder/1.0 (word game)",
            "Accept": "application/sparql-results+json", "Content-Type": "application/x-www-form-urlencoded"})
        try:
            with urllib.request.urlopen(req, timeout=600) as r:
                return json.load(r)["results"]["bindings"]
        except Exception as e:
            if i == tries - 1: raise
            time.sleep(15 * (i + 1))

EN = "?a rdfs:label ?l . FILTER(lang(?l)='en')"
COMMON = "?a wdt:P1843 ?l . FILTER(lang(?l)='en')"          # taxon common name in English
def taxon(*qids): return "VALUES ?root { " + " ".join("wd:" + q for q in qids) + " } ?a wdt:P171* ?root . ?a wdt:P105 wd:Q7432 . " + COMMON
def taxon_any_rank(*qids): return "VALUES ?root { " + " ".join("wd:" + q for q in qids) + " } ?a wdt:P171* ?root . " + EN
def inst(qid, minsl=0, sub=True):
    path = "wdt:P31/wdt:P279*" if sub else "wdt:P31"
    return f"?a {path} wd:{qid} . {EN}" + (f" ?a wikibase:sitelinks ?s0 . FILTER(?s0 >= {minsl})" if minsl else "")
def job(qids, minsl):
    return "VALUES ?o { " + " ".join("wd:" + q for q in qids) + f" }} ?a wdt:P106 ?o . ?a wdt:P31 wd:Q5 . {EN} ?a wikibase:sitelinks ?s0 . FILTER(?s0 >= {minsl})"
def genre(qid, minsl=2):
    return (f"?a wdt:P136/wdt:P279* wd:{qid} . VALUES ?t {{ wd:Q5 wd:Q215380 wd:Q2088357 wd:Q9212979 }} ?a wdt:P31 ?t . {EN}"
            f" ?a wikibase:sitelinks ?s0 . FILTER(?s0 >= {minsl})")

SETS = {
    "Name a bird": taxon("Q5113"),
    "Name a mammal": taxon("Q7377"),
    "Name a type of fish": taxon("Q127282", "Q25371"),
    "Name an insect": taxon("Q1390"),
    "Name a reptile or amphibian": taxon("Q10811", "Q10908"),
    "Name a sea creature": taxon("Q25371", "Q160830", "Q25326", "Q25349", "Q160846"),
    "Name a dinosaur or prehistoric reptile": "VALUES ?root { wd:Q430 wd:Q25390 wd:Q131113 } ?a wdt:P171* ?root . ?a wdt:P105 wd:Q34740 . " + EN,
    "Name a dog breed": inst("Q39367", sub=False),
    "Name a cat breed": inst("Q43577", sub=False),
    "Name a flower": "?a wdt:P171* wd:Q25314 . ?a wdt:P105 wd:Q7432 . " + COMMON + " ?a wikibase:sitelinks ?s0 . FILTER(?s0 >= 2)",
    "Name a type of tree": "?a wdt:P171* wd:Q25314 . ?a wdt:P105 wd:Q7432 . " + COMMON + " FILTER(CONTAINS(LCASE(?l), 'tree') || CONTAINS(LCASE(?l), 'oak') || CONTAINS(LCASE(?l), 'pine') || CONTAINS(LCASE(?l), 'maple') || CONTAINS(LCASE(?l), 'palm') || CONTAINS(LCASE(?l), 'birch') || CONTAINS(LCASE(?l), 'fir') || CONTAINS(LCASE(?l), 'spruce') || CONTAINS(LCASE(?l), 'elm') || CONTAINS(LCASE(?l), 'ash') || CONTAINS(LCASE(?l), 'willow') || CONTAINS(LCASE(?l), 'cedar') || CONTAINS(LCASE(?l), 'eucalyptus') || CONTAINS(LCASE(?l), 'acacia'))",
    "Name a fruit": inst("Q1364"),
    "Name a vegetable": inst("Q11004"),
    "Name a cheese": inst("Q10943"),
    "Name a type of bread": inst("Q7802"),
    "Name a dessert": inst("Q182940"),
    "Name a type of soup": inst("Q41415"),
    "Name a type of sandwich": inst("Q28803"),
    "Name a pasta shape": inst("Q178"),
    "Name a cocktail": inst("Q134768"),
    "Name a type of candy": inst("Q185583"),
    "Name a sauce or condiment": inst("Q178359") + " UNION { ?a wdt:P31/wdt:P279* wd:Q2596997 . " + EN + " }",
    "Name a herb or spice": inst("Q42527"),
    "Name a food": inst("Q746549", 2),
    "Name a movie": inst("Q11424", 8, sub=False),
    "Name a TV show": inst("Q5398426", 5),
    "Name a famous video game": inst("Q7889", 5, sub=False),
    "Name an anime": "VALUES ?t { wd:Q63952888 wd:Q20650540 wd:Q1107 } ?a wdt:P31 ?t . " + EN,
    "Name a book or novel": "VALUES ?t { wd:Q7725634 wd:Q8261 wd:Q47461344 } ?a wdt:P31 ?t . " + EN + " ?a wikibase:sitelinks ?s0 . FILTER(?s0 >= 5)",
    "Name a Disney or Pixar movie": "VALUES ?c { wd:Q191224 wd:Q127552 wd:Q1047410 wd:Q1323594 } ?a wdt:P272 ?c . ?a wdt:P31 wd:Q11424 . " + EN,
    "Name an actor or actress": job(["Q33999", "Q10800557", "Q10798782", "Q2259451"], 12),
    "Name a famous athlete": "?a wdt:P106/wdt:P279* wd:Q2066131 . ?a wdt:P31 wd:Q5 . " + EN + " ?a wikibase:sitelinks ?s0 . FILTER(?s0 >= 25)",
    "Name a famous person": "?a wdt:P31 wd:Q5 . " + EN + " ?a wikibase:sitelinks ?s0 . FILTER(?s0 >= 45)",
    "Name a rapper": job(["Q2252262"], 2),
    "Name a famous singer": job(["Q177220", "Q488205"], 15),
    "Name a famous band": "VALUES ?t { wd:Q215380 wd:Q2088357 } ?a wdt:P31 ?t . " + EN + " ?a wikibase:sitelinks ?s0 . FILTER(?s0 >= 8)",
    "Name a pop star": genre("Q37073", 6),
    "Name a rock band or rock artist": genre("Q11399", 4),
    "Name a metal band": genre("Q38848", 2),
    "Name an R&B or soul singer": genre("Q45981", 2) + " } UNION { " + genre("Q131272", 2),
    "Name a country singer or band": genre("Q83440", 2),
    "Name a jazz musician": genre("Q8341", 3),
    "Name a punk, emo or pop-punk band": genre("Q3071", 2),
    "Name a reggae, dancehall or ska artist": genre("Q9794", 2),
    "Name a DJ or electronic music artist": genre("Q9778", 3) + " } UNION { " + job(["Q130857"], 3),
    "Name a K-pop group or artist": genre("Q213665", 1),
    "Name a classical composer": job(["Q36834"], 6),
    "Name a famous painter": job(["Q1028181"], 10),
    "Name a famous scientist": "?a wdt:P106/wdt:P279* wd:Q901 . ?a wdt:P31 wd:Q5 . " + EN + " ?a wikibase:sitelinks ?s0 . FILTER(?s0 >= 20)",
    "Name a YouTuber or streamer": job(["Q17125263", "Q57414145"], 2),
    "Name a city in the world": inst("Q515", 12),
    "Name a language": inst("Q34770", 5),
    "Name a mythical creature": inst("Q2239243"),
    "Name a figure from Greek mythology": "?a wdt:P1080 wd:Q34726 . " + EN,
    "Name a Pokémon": inst("Q3966183", sub=False),
    "Name a superhero": inst("Q188784"),
    "Name a Harry Potter character": "?a wdt:P1080 wd:Q5410773 . " + EN,
    "Name a Star Wars character": "?a wdt:P1080 wd:Q462 . " + EN,
    "Name a board game": inst("Q131436", 2),
    "Name a car brand": "VALUES ?t { wd:Q786820 wd:Q936518 } ?a wdt:P31 ?t . " + EN + " ?a wikibase:sitelinks ?s0 . FILTER(?s0 >= 3)",
    "Name a sport": inst("Q349", 3),
    "Name a dance style": inst("Q11639", 2),
    "Name a musical instrument": inst("Q34379", 2),
    "Name a programming language": inst("Q9143", 2),
    "Name a holiday or celebration": inst("Q1445650", 5),
    "Name a currency (past or present)": inst("Q8142", 2),
    "Name a constellation": inst("Q8928", sub=False),
    "Name a cartoon character": inst("Q15711870", 3),
}
# merged prompts reuse the sets of their parts
MERGED = {
    "Name an animal": ["Name a bird", "Name a mammal", "Name a type of fish", "Name an insect", "Name a reptile or amphibian", "Name a sea creature"],
    "Name a musician or music artist": ["Name a rapper", "Name a famous singer", "Name a famous band", "Name a rock band or rock artist", "Name a metal band",
        "Name an R&B or soul singer", "Name a country singer or band", "Name a jazz musician", "Name a punk, emo or pop-punk band",
        "Name a reggae, dancehall or ska artist", "Name a DJ or electronic music artist", "Name a K-pop group or artist", "Name a pop star", "Name a classical composer"],
}

PAREN = re.compile(r"\s*\([^)]*\)\s*$")
def clean(l):
    l = PAREN.sub("", l).strip()
    if not l or re.match(r"^Q\d+$", l) or len(l) > 60 or re.search(r"[<>{}]|https?:", l): return None
    return l

def slug(q): return re.sub(r"[^a-z0-9]+", "-", q.lower()).strip("-")

def main():
    os.makedirs(OUT, exist_ok=True)
    built = {}
    for q, where in SETS.items():
        if "{" in where and where.count("UNION"):
            where = "{ " + where + " }"
        t = time.time()
        try:
            rows = query(where)
        except Exception as e:
            print(f"{q}: FAILED {e}", flush=True); continue
        best = {}
        for r in rows:
            l = clean(r["l"]["value"])
            if not l: continue
            sl = int(r.get("sl", {}).get("value", 0) or 0)
            k = re.sub(r"[^a-z0-9]", "", l.lower())
            if k and (k not in best or sl > best[k][1]): best[k] = (l, sl)
        names = [l for l, sl in sorted(best.values(), key=lambda x: (-x[1], x[0]))][:CAP]
        built[q] = names
        print(f"{q}: {len(names)} answers ({time.time() - t:.1f}s)", flush=True)
    for q, parts in MERGED.items():
        seen, names = set(), []
        for part in parts:
            for n in built.get(part, []):
                k = re.sub(r"[^a-z0-9]", "", n.lower())
                if k not in seen: seen.add(k); names.append(n)
        built[q] = names[: CAP * 2]
        print(f"{q}: {len(built[q])} answers (merged)")
    index = {}
    for q, names in built.items():
        if len(names) < 5: continue
        s = slug(q); index[q] = s
        with open(os.path.join(OUT, s + ".json"), "w") as f:
            json.dump(names, f, ensure_ascii=False, separators=(",", ":"))
    json.dump(index, open(os.path.join(OUT, "index.json"), "w"), ensure_ascii=False, indent=0)
    print("wrote", len(index), "sets")

if __name__ == "__main__":
    main()
