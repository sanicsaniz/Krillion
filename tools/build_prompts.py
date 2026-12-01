#!/usr/bin/env python3
"""Generate Constellation prompts from Wikidata (via the QLever mirror).

Each prompt is "Name a <thing> ..." with a list of accepted answers ordered
most-known -> least-known, using Wikipedia sitelink counts as the starting
rarity. Output goes to prompts/w/<n>.json plus prompts/index.json.

    python3 tools/build_prompts.py            # query + write
    python3 tools/build_prompts.py --cached   # rebuild from cached query results

Answers never contain anything but Wikidata English labels.
"""
import json, os, random, re, sys, time, urllib.parse, urllib.request
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.environ.get("WD_CACHE", "/tmp/wd-cache")
OUT = os.path.join(ROOT, "prompts")
ENDPOINT = "https://qlever.dev/api/wikidata"
MIN_ANSWERS = 25
MAX_ANSWERS = 300
TARGET = 10000
HAND_COUNT_FILE = os.path.join(OUT, "hand_count.txt")  # how many hand-written prompts exist in index.html

PFX = """PREFIX wd: <http://www.wikidata.org/entity/>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>
PREFIX wikibase: <http://wikiba.se/ontology#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
"""

def query(sparql, tries=6):
    data = urllib.parse.urlencode({"query": PFX + sparql}).encode()
    for i in range(tries):
        req = urllib.request.Request(ENDPOINT, data=data, headers={
            "User-Agent": "ConstellationPromptBuilder/1.0 (word game prompt generator)",
            "Accept": "application/sparql-results+json",
            "Content-Type": "application/x-www-form-urlencoded"})
        try:
            with urllib.request.urlopen(req, timeout=600) as r:
                return json.load(r)["results"]["bindings"]
        except urllib.error.HTTPError as e:
            if e.code in (429, 502, 503, 504) and i < tries - 1:
                time.sleep(20 * (i + 1)); continue
            raise
        except (urllib.error.URLError, TimeoutError):
            if i < tries - 1: time.sleep(20 * (i + 1)); continue
            raise

# Every family query returns ?s (subject) ?sl2 (subject sitelinks) ?sLabel ?a (answer) ?al (answer label) ?sl (answer sitelinks)
LBL = "?s rdfs:label ?sLabel . FILTER(lang(?sLabel)='en') ?a rdfs:label ?al . FILTER(lang(?al)='en') ?a wikibase:sitelinks ?sl . ?s wikibase:sitelinks ?sl2 ."

def fam(name, text, where, people=False, min_answers=MIN_ANSWERS, min_sub_links=0):
    return {"name": name, "text": text, "where": where, "people": people, "min": min_answers, "minsub": min_sub_links}

def teams(qid, minsl, label):
    return fam(f"team-{qid}", "Name a " + label + " who played for {s}",
               f"?s wdt:P31 wd:{qid} . ?a wdt:P54 ?s . ?a wdt:P31 wd:Q5 . {LBL} FILTER(?sl2 >= {minsl} && ?sl >= 2)", people=True)

FAMILIES = [
    fam("cast", "Name a film starring {s}", f"?a wdt:P31 wd:Q11424 . ?a wdt:P161 ?s . {LBL} FILTER(?sl2 >= 50)"),
    fam("director", "Name a film directed by {s}", f"?a wdt:P31 wd:Q11424 . ?a wdt:P57 ?s . {LBL} FILTER(?sl2 >= 40)"),
    teams("Q476028", 40, "footballer"),
    teams("Q6979593", 30, "footballer"),
    teams("Q13393265", 25, "basketball player"),
    teams("Q4498974", 25, "hockey player"),
    teams("Q13027888", 25, "baseball player"),
    teams("Q17156793", 25, "football player"),
    fam("alumni", "Name someone who studied at {s}", f"?s wdt:P31 wd:Q3918 . ?a wdt:P69 ?s . ?a wdt:P31 wd:Q5 . {LBL} FILTER(?sl2 >= 60 && ?sl >= 15)", people=True),
    fam("born-city", "Name a famous person born in {s}", f"VALUES ?ct {{ wd:Q515 wd:Q1549591 wd:Q1637706 wd:Q200250 }} ?s wdt:P31 ?ct . ?a wdt:P19 ?s . ?a wdt:P31 wd:Q5 . {LBL} FILTER(?sl2 >= 80 && ?sl >= 15)", people=True),
    fam("book", "Name a book by {s}", f"VALUES ?bt {{ wd:Q7725634 wd:Q8261 wd:Q47461344 wd:Q571 }} ?a wdt:P31 ?bt . ?a wdt:P50 ?s . {LBL} FILTER(?sl2 >= 30)"),
    fam("album", "Name an album by {s}", f"?a wdt:P31 wd:Q482994 . ?a wdt:P175 ?s . {LBL} FILTER(?sl2 >= 30)"),
    fam("song", "Name a song by {s}", f"VALUES ?st {{ wd:Q7366 wd:Q134556 wd:Q105543609 }} ?a wdt:P31 ?st . ?a wdt:P175 ?s . {LBL} FILTER(?sl2 >= 30)"),
    fam("game-platform", "Name a video game on {s}", f"?a wdt:P31 wd:Q7889 . ?a wdt:P400 ?s . {LBL} FILTER(?sl2 >= 30 && ?sl >= 3)"),
    fam("game-dev", "Name a video game developed by {s}", f"?a wdt:P31 wd:Q7889 . ?a wdt:P178 ?s . {LBL} FILTER(?sl2 >= 20)"),
    fam("painting", "Name a painting by {s}", f"?a wdt:P31 wd:Q3305213 . ?a wdt:P170 ?s . {LBL} FILTER(?sl2 >= 40 && ?sl >= 2)"),
    fam("character", "Name a character from {s}", f"?a wdt:P1441 ?s . {LBL} FILTER(?sl2 >= 40)"),
    fam("city", "Name a city in {s}", f"VALUES ?ct {{ wd:Q515 wd:Q1549591 wd:Q1637706 wd:Q200250 wd:Q1093829 }} ?a wdt:P31 ?ct . ?a wdt:P17 ?s . ?s wdt:P31 wd:Q6256 . {LBL}"),
    fam("river", "Name a river in {s}", f"?a wdt:P31 wd:Q4022 . ?a wdt:P17 ?s . ?s wdt:P31 wd:Q6256 . {LBL} FILTER(?sl >= 3)"),
    fam("mountain", "Name a mountain in {s}", f"?a wdt:P31 wd:Q8502 . ?a wdt:P17 ?s . ?s wdt:P31 wd:Q6256 . {LBL} FILTER(?sl >= 3)"),
    fam("island", "Name an island of {s}", f"?a wdt:P31 wd:Q23442 . ?a wdt:P17 ?s . ?s wdt:P31 wd:Q6256 . {LBL} FILTER(?sl >= 3)"),
    fam("lake", "Name a lake in {s}", f"?a wdt:P31 wd:Q23397 . ?a wdt:P17 ?s . ?s wdt:P31 wd:Q6256 . {LBL} FILTER(?sl >= 3)"),
    fam("us-city2", "Name a city or town in {s}", f"?s wdt:P31 wd:Q35657 . ?a wdt:P31 wd:Q1093829 . ?a wdt:P131/wdt:P131 ?s . {LBL} FILTER(?sl >= 8)"),
    fam("tv-country2", "Name a TV series from {s}", f"?a wdt:P31 wd:Q5398426 . ?a wdt:P495 ?s . ?s wdt:P31 wd:Q6256 . {LBL} FILTER(?sl >= 4)"),
    fam("film-country", "Name a film from {s}", f"?a wdt:P31 wd:Q11424 . ?a wdt:P495 ?s . ?s wdt:P31 wd:Q6256 . {LBL} FILTER(?sl >= 10)"),
    # wider nets for the biggest families (duplicates are merged by question)
    fam("cast-wide", "Name a film starring {s}", f"?a wdt:P31 wd:Q11424 . ?a wdt:P161 ?s . {LBL} FILTER(?sl2 >= 30)"),
    fam("director-wide", "Name a film directed by {s}", f"?a wdt:P31 wd:Q11424 . ?a wdt:P57 ?s . {LBL} FILTER(?sl2 >= 25)"),
    fam("club-wide", "Name a footballer who played for {s}", f"?s wdt:P31 wd:Q476028 . ?a wdt:P54 ?s . ?a wdt:P31 wd:Q5 . {LBL} FILTER(?sl2 >= 25 && ?sl >= 2)", people=True),
    fam("alumni-wide", "Name someone who studied at {s}", f"?s wdt:P31 wd:Q3918 . ?a wdt:P69 ?s . ?a wdt:P31 wd:Q5 . {LBL} FILTER(?sl2 >= 40 && ?sl >= 8)", people=True),
    fam("born-city-wide", "Name a famous person born in {s}", f"VALUES ?ct {{ wd:Q515 wd:Q1549591 wd:Q1637706 wd:Q200250 }} ?s wdt:P31 ?ct . ?a wdt:P19 ?s . ?a wdt:P31 wd:Q5 . {LBL} FILTER(?sl2 >= 50 && ?sl >= 12)", people=True),
    fam("book-wide", "Name a book by {s}", f"VALUES ?bt {{ wd:Q7725634 wd:Q8261 wd:Q47461344 wd:Q571 }} ?a wdt:P31 ?bt . ?a wdt:P50 ?s . {LBL} FILTER(?sl2 >= 20)"),
    fam("album-wide", "Name an album by {s}", f"?a wdt:P31 wd:Q482994 . ?a wdt:P175 ?s . {LBL} FILTER(?sl2 >= 20)"),
    fam("song-wide", "Name a song by {s}", f"VALUES ?st {{ wd:Q7366 wd:Q134556 wd:Q105543609 }} ?a wdt:P31 ?st . ?a wdt:P175 ?s . {LBL} FILTER(?sl2 >= 20)"),
    fam("genre-artist", "Name a {s} artist", f"?s wdt:P31 wd:Q188451 . ?a wdt:P136 ?s . VALUES ?at {{ wd:Q5 wd:Q215380 }} ?a wdt:P31 ?at . {LBL} FILTER(?sl2 >= 40 && ?sl >= 10)"),
    fam("band-member", "Name a member of {s}", f"?s wdt:P31 wd:Q215380 . ?a wdt:P463 ?s . {LBL} FILTER(?sl2 >= 60)", people=True),
]

# "Name a <occupation> from <country>"
OCCUPATIONS = {
    "Q33999": "actor", "Q177220": "singer", "Q937857": "footballer", "Q1028181": "painter", "Q36180": "writer",
    "Q82955": "politician", "Q36834": "composer", "Q49757": "poet", "Q2526255": "film director", "Q2252262": "rapper",
    "Q3665646": "basketball player", "Q10833314": "tennis player", "Q169470": "physicist", "Q593644": "chemist",
    "Q170790": "mathematician", "Q42973": "architect", "Q4964182": "philosopher", "Q245068": "comedian",
    "Q4610556": "model", "Q378622": "racing driver", "Q10873124": "chess player", "Q11338576": "boxer",
    "Q2309784": "cyclist", "Q855091": "guitarist", "Q6625963": "novelist", "Q11631": "astronaut", "Q205375": "inventor",
    "Q11900058": "explorer", "Q1930187": "journalist", "Q639669": "musician", "Q2066131": "athlete", "Q1281618": "sculptor",
    "Q33231": "photographer", "Q131524": "entrepreneur", "Q3282637": "film producer", "Q10800557": "film actor",
    "Q488205": "singer-songwriter", "Q753110": "songwriter", "Q2259451": "stage actor", "Q5716684": "dancer",
}
for qid, label in OCCUPATIONS.items():
    article = "an" if label[0] in "aeiou" else "a"
    FAMILIES.append(fam(f"occ-{qid}", f"Name {article} {label} from {{s}}",
        f"?a wdt:P106 wd:{qid} . ?a wdt:P27 ?s . ?s wdt:P31 wd:Q6256 . {LBL} FILTER(?sl >= 10)", people=True))

# "Name a film released in <year>" (subject is a year, built separately)
YEAR_FAMILIES = [
    ("film-year", "Name a film released in {s}", "wd:Q11424", 1930, 12),
    ("song-year", "Name a song released in {s}", "wd:Q7366 wd:Q134556", 1950, 8),
    ("album-year", "Name an album released in {s}", "wd:Q482994", 1955, 10),
    ("game-year", "Name a video game released in {s}", "wd:Q7889", 1980, 10),
    ("novel-year", "Name a novel published in {s}", "wd:Q7725634 wd:Q8261", 1850, 10),
]

PAREN = re.compile(r"\s*\([^)]*\)\s*$")
BAD = re.compile(r"^Q\d+$|https?:|[<>{}]")

def clean(label):
    label = PAREN.sub("", label).strip()
    return label if label and not BAD.search(label) and len(label) <= 60 else None

def load_family(f):
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, f["name"] + ".json")
    if os.path.exists(path):
        return json.load(open(path))
    if "--cached" in sys.argv:
        return []
    sparql = f"SELECT ?s ?sLabel ?sl2 ?a ?al ?sl WHERE {{ {f['where']} }}"
    t = time.time()
    rows = query(sparql)
    out = [[r["s"]["value"].rsplit("/", 1)[1], r["sLabel"]["value"], int(r["sl2"]["value"]),
            r["a"]["value"].rsplit("/", 1)[1], r["al"]["value"], int(r["sl"]["value"])] for r in rows]
    json.dump(out, open(path, "w"))
    print(f"  {f['name']}: {len(out)} rows in {time.time() - t:.1f}s", flush=True)
    time.sleep(2)
    return out

def load_years(name, types, y0, minsl):
    path = os.path.join(CACHE, name + ".json")
    if os.path.exists(path): return json.load(open(path))
    if "--cached" in sys.argv: return []
    rows = query(f"""SELECT ?y ?a ?al ?sl WHERE {{ VALUES ?t {{ {types} }} ?a wdt:P31 ?t . ?a wdt:P577 ?d . BIND(YEAR(?d) AS ?y) FILTER(?y >= {y0} && ?y <= 2025)
      ?a wikibase:sitelinks ?sl . FILTER(?sl >= {minsl}) ?a rdfs:label ?al . FILTER(lang(?al)='en') }}""")
    out = [[str(int(float(r["y"]["value"]))), str(int(float(r["y"]["value"]))), 999, r["a"]["value"].rsplit("/", 1)[1], r["al"]["value"], int(r["sl"]["value"])] for r in rows]
    json.dump(out, open(path, "w"))
    print(f"  {name}: {len(out)} rows", flush=True)
    return out

THE = re.compile(r"^(United |Republic |Kingdom |Federated |Democratic |Central African|Czech Republic|Dominican Republic|Netherlands|Philippines|Bahamas|Gambia|Maldives|Marshall Islands|Solomon Islands|Comoros|Seychelles|Ivory Coast|Vatican|Congo|Soviet Union|State of Palestine)")
def subject_text(f, slabel):
    if "from {s}" in f["text"] or " in {s}" in f["text"] or " of {s}" in f["text"]:
        if THE.match(slabel): slabel = "the " + slabel
    return f["text"].replace("{s}", slabel)

def group(rows, f):
    by = defaultdict(dict)       # subject -> answer qid -> (label, sitelinks)
    meta = {}
    for s, slabel, ssl, a, al, sl in rows:
        if a == s: continue
        meta[s] = (slabel, ssl)
        lab = clean(al)
        if not lab: continue
        prev = by[s].get(a)
        if not prev or sl > prev[1]: by[s][a] = (lab, sl)
    prompts = []
    for s, answers in by.items():
        slabel, ssl = meta[s]
        slabel = clean(slabel)
        if not slabel: continue
        seen, lst = set(), []
        for lab, sl in sorted(answers.values(), key=lambda x: -x[1]):
            k = re.sub(r"[^a-z0-9]", "", lab.lower())
            if not k or k in seen or k == re.sub(r"[^a-z0-9]", "", slabel.lower()): continue
            seen.add(k); lst.append(lab)
        if len(lst) < f["min"]: continue
        prompts.append({"q": subject_text(f, slabel), "a": lst[:MAX_ANSWERS], "k": "p" if f["people"] else "", "fam": f["name"], "w": ssl})
    return prompts

def main():
    random.seed(20261201)
    allp = []
    for f in FAMILIES:
        try:
            rows = load_family(f)
        except Exception as e:
            print(f"  {f['name']}: FAILED {e}", flush=True); continue
        ps = group(rows, f)
        print(f"{f['name']:>16}: {len(ps)} prompts", flush=True)
        allp += ps
    for name, text, types, y0, minsl in YEAR_FAMILIES:
        try:
            ps = group(load_years(name, types, y0, minsl), {"name": name, "text": text, "people": False, "min": MIN_ANSWERS})
        except Exception as e:
            print(f"  {name}: FAILED {e}", flush=True); continue
        print(f"{name:>16}: {len(ps)} prompts", flush=True); allp += ps

    # dedupe questions, prefer the bigger list
    best = {}
    for p in allp:
        k = p["q"].lower()
        if k not in best or len(p["a"]) > len(best[k]["a"]): best[k] = p
    allp = list(best.values())
    # keep the most recognisable subjects if over target, but cap any one family at 30% so it stays varied
    allp.sort(key=lambda p: (-p["w"], -len(p["a"])))
    cap = int(TARGET * 0.3)
    per_fam, chosen = defaultdict(int), []
    for p in allp:
        base = p["fam"].replace("-wide", "")
        if per_fam[base] >= cap: continue
        per_fam[base] += 1; chosen.append(p)
        if len(chosen) >= TARGET: break
    print("chosen", len(chosen), dict(sorted(per_fam.items(), key=lambda x: -x[1])[:12]))

    # write files: stable order = sorted by question so ids don't depend on query order
    chosen.sort(key=lambda p: p["q"])
    wdir = os.path.join(OUT, "w")
    os.makedirs(wdir, exist_ok=True)
    for fn in os.listdir(wdir): os.remove(os.path.join(wdir, fn))
    for i, p in enumerate(chosen):
        with open(os.path.join(wdir, f"{i}.json"), "w") as fh:
            json.dump({"q": p["q"], "a": p["a"], "k": p["k"]}, fh, ensure_ascii=False, separators=(",", ":"))

    # daily schedule: every prompt exactly once, hand-written ones spread through it
    hand = int(open(HAND_COUNT_FILE).read().strip()) if os.path.exists(HAND_COUNT_FILE) else 0
    ids_by_fame = [f"w{i}" for i, _ in sorted(enumerate(chosen), key=lambda x: (-x[1]["w"], -len(x[1]["a"])))]
    ids = []
    for b in range(0, len(ids_by_fame), 1000):
        block = ids_by_fame[b:b + 1000]; random.shuffle(block); ids += block
    hand_ids = [f"h{i}" for i in range(hand)]
    random.shuffle(hand_ids)
    order, step = list(ids), max(1, len(ids) // max(1, len(hand_ids)))
    for j, h in enumerate(hand_ids): order.insert(min(len(order), j * (step + 1) + random.randrange(step)), h)
    assert len(set(order)) == len(order)
    with open(os.path.join(OUT, "index.json"), "w") as fh:
        json.dump({"v": 1, "count": len(chosen), "hand": hand, "order": order}, fh, separators=(",", ":"))
    print("wrote", len(chosen), "prompts;", len(order), "in the daily schedule =", len(order) // 10, "days")

if __name__ == "__main__":
    main()
