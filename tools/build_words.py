#!/usr/bin/env python3
"""Build the word dictionary and the ~10,000 word prompts for Constellation.

Outputs (in words/):
  dict.txt      one word per line, most common first (rarity = position)
  rhymes.json   {target: [rhyming words, most common first]}
  prompts.json  [[type, arg], ...] in daily-schedule order (never reorder
                existing entries; append new ones at the end)

Needs: pip install wordfreq pronouncing english-words better-profanity
"""
import json, os, random, re
from collections import defaultdict
import wordfreq, pronouncing, better_profanity
from english_words import get_english_words_set

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "words")
MIN, MAX = 200, 100000       # answers per prompt (no practical upper limit)
RHYME_MIN = 40                # rhymes come from a pronouncing dictionary, so groups are smaller
TARGET = 10000

# Swear words and adult words are fine as answers; slurs and hate terms are not.
# better_profanity's list mixes both, so allow the everyday swear/adult words and block the rest by exact word
# (plus simple plural/verb forms). No substring blocking, so "analysis", "canal" or "Scunthorpe" are fine.
ALLOW = set("""fuck fucks fucked fucker fuckers fucking motherfucker motherfuckers shit shits shitty shitting bullshit
damn damned goddamn hell ass asses asshole assholes arse arsehole bitch bitches bitchy bastard bastards crap crappy
piss pissed pissing dick dicks cock cocks pussy pussies tits titty titties boob boobs boobies penis penises vagina
vaginas sex sexy sexual horny porn porno pornography dildo dildos vibrator vibrators condom condoms orgasm orgasms
nude nudes naked butt butts booty wanker wank bollocks bugger twat cunt cunts prick pricks knob jizz cum cumming
slut sluts whore whores hoe hoes thong lube erection boner balls ballsack nipple nipples buttocks anal anus rectum
semen sperm testicle testicles scrotum clitoris clit masturbate masturbation stripper strippers hooker hookers
weed stoned drunk hungover""".split())
prof = {l.strip().lower() for l in open(os.path.join(os.path.dirname(better_profanity.__file__), "profanity_wordlist.txt")) if l.strip()}
BLOCK = {w for w in prof if w not in ALLOW and w.isalpha()}
def blocked(w):
    if w in BLOCK: return True
    for suf in ("s", "es", "ed", "ing", "er", "ers"):
        if w.endswith(suf) and w[: -len(suf)] in BLOCK: return True
    return False
dictionary = get_english_words_set(["gcide"], lower=True, alpha=True) | get_english_words_set(["web2"], lower=True, alpha=True)

def ok(w):
    return 2 <= len(w) <= 20 and w.isalpha() and w.isascii() and not blocked(w)

# Every word that makes sense: the full dictionaries, plus everyday word forms (plurals, -ing, -ed, -er, -ly...)
# that wordfreq sees in real text and whose stem is a dictionary word. Ordered most common first.
SUFFIXES = ("s", "es", "ed", "d", "ing", "er", "ers", "est", "ly", "ies", "ied", "ness", "ment", "ful", "less", "able", "y")
def stem_ok(w):
    for suf in SUFFIXES:
        if w.endswith(suf) and len(w) - len(suf) >= 2:
            b = w[: -len(suf)]
            if b in dictionary or b + "e" in dictionary or (b.endswith("i") and b[:-1] + "y" in dictionary) or (len(b) > 2 and b[-1] == b[-2] and b[:-1] in dictionary):
                return True
    return False
freq_words = [w for w in wordfreq.top_n_list("en", 400000) if ok(w) and wordfreq.zipf_frequency(w, "en") >= 1.5]
keep = [w for w in freq_words if w in dictionary or stem_ok(w) or w in ALLOW or wordfreq.zipf_frequency(w, "en") >= 3.0]   # common in real text counts too (selfie, emoji...)
seen = set(keep)
rest = sorted(w for w in dictionary if ok(w) and len(w) >= 3 and w not in seen)
vocab = keep + rest
rank = {w: i for i, w in enumerate(vocab)}
print("vocab", len(vocab))

def matches(pred): return [w for w in vocab if pred(w)]
cands = defaultdict(list)    # type -> [(arg, n_answers, fun_score)]
letters = "abcdefghijklmnopqrstuvwxyz"

# starts with 1-3 letters, ends with 2-4 letters
starts, ends = defaultdict(int), defaultdict(int)
for w in vocab:
    for k in (2, 3, 4): starts[w[:k]] += 1
    for k in (2, 3, 4, 5): ends[w[-k:]] += 1
for a, n in starts.items():
    if MIN <= n <= MAX: cands["s"].append((a, n))
for a, n in ends.items():
    if MIN <= n <= MAX and len(a) >= 2: cands["e"].append((a, n))
# starts with X and ends with Y
se = defaultdict(int)
for w in vocab: se[w[0] + w[-1]] += 1
for a, n in se.items():
    if MIN <= n <= MAX: cands["se"].append((a, n))
# N-letter word starting with X
ls = defaultdict(int)
for w in vocab:
    if 4 <= len(w) <= 9: ls[f"{len(w)}{w[0]}"] += 1
for a, n in ls.items():
    if MIN <= n <= MAX: cands["l"].append((a, n))
# N-letter word ending in X
le = defaultdict(int)
for w in vocab:
    if 4 <= len(w) <= 9:
        for k in (1, 2): le[f"{len(w)}{w[-k:]}"] += 1
for a, n in le.items():
    if MIN <= n <= MAX: cands["le"].append((a, n))
# contains (not at the start/end-only, any position)
cont = defaultdict(int)
for w in vocab:
    seen = set()
    for k in (2, 3, 4):
        for i in range(len(w) - k + 1):
            seen.add(w[i:i + k])
    for s in seen: cont[s] += 1
for a, n in cont.items():
    if MIN <= n <= MAX: cands["c"].append((a, n))
# rhymes with a common word: words grouped by rhyming part, prompt = a common word in the group
group_of, groups = {}, defaultdict(list)
for w in vocab:
    ph = pronouncing.phones_for_word(w)
    if not ph: continue
    key = pronouncing.rhyming_part(ph[0])
    group_of[w] = key; groups[key].append(w)        # vocab order = most common first
for w in vocab[:20000]:
    g = group_of.get(w)
    if g and RHYME_MIN + 1 <= len(groups[g]): cands["r"].append((w, len(groups[g]) - 1))
for k in cands: print(k, len(cands[k]))

# Choose a varied set: quotas per type (fun ones first), then fill with "contains".
quota = {"r": 6000, "s": 2200, "e": 1800, "se": 500, "l": 300, "le": 900}
rng = random.Random(20261201)
chosen = []
for t, q in quota.items():
    lst = sorted(cands[t], key=lambda x: -x[1])        # bigger answer lists first
    chosen += [[t, a] for a, _ in lst[:q]]
rest = sorted(cands["c"], key=lambda x: -x[1])
chosen += [["c", a] for a, _ in rest[:max(0, TARGET - len(chosen))]]
rng.shuffle(chosen)
print("chosen", len(chosen))

os.makedirs(OUT, exist_ok=True)
open(os.path.join(OUT, "dict.txt"), "w").write("\n".join(vocab))
# rhymes.json: {"g": [[words in group], ...], "t": {target: group index}}
used = sorted({group_of[a] for t, a in chosen if t == "r"})
gi = {g: i for i, g in enumerate(used)}
json.dump({"g": [groups[g][:MAX] for g in used], "t": {a: gi[group_of[a]] for t, a in chosen if t == "r"}}, open(os.path.join(OUT, "rhymes.json"), "w"), separators=(",", ":"))
json.dump(chosen, open(os.path.join(OUT, "prompts.json"), "w"), separators=(",", ":"))
