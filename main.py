#!/usr/bin/env python3
"""One-case evidence retrieval over memeval's PMB event projection.

Eligibility implements the public gold rule.  Ranking is alias-aware and
idf-weighted, with conservative edit-distance matching, supersession and
relation expansion, and a guard against unsupported keyword queries.
"""
import glob
import json
import math
import os
import re
import sys
from collections import Counter

STOP = set("a an the my our me i we you it its is are was were be been being do does did doing have has had of to for in on at by with from about into across these this that those should would could can may will just really more most some any all not no don't dont so and or but if then than what which who whom whose how why when where while as he she they them his her their our us up out over under again very own same such here there once only also using".split())
INTENT = set("how what why when where who which should can could would tell explain describe suggest please do does is are we my our i you looking thinking".split())
SYNONYMS = {
    "city": "moved lives living located address hometown town",
    "live": "moved lives living located hometown",
    "lives": "moved lives living located hometown",
    "living": "moved lives located hometown",
    "location": "moved lives located address hometown",
    "where": "moved lives located hometown",
    "country": "moved lives located hometown",
    "home": "moved lives located hometown",
    "address": "moved lives located",
    "move": "moved lives located",
    "born": "birth hometown",
    "age": "old born",
    "name": "called named",
}


def words(s):
    return [w for w in re.findall(r"[a-z0-9]+", s.lower()) if w not in STOP]


def edit1(a, b):
    if a == b:
        return True
    if abs(len(a) - len(b)) > 1 or min(len(a), len(b)) < 4:
        return False
    if len(a) == len(b):
        diffs = [i for i in range(len(a)) if a[i] != b[i]]
        if len(diffs) == 2 and diffs[1] == diffs[0] + 1 and a[diffs[0]] == b[diffs[1]] and a[diffs[1]] == b[diffs[0]]:
            return True
    if len(a) > len(b):
        a, b = b, a
    prev = list(range(len(a) + 1))
    for j, ch in enumerate(b, 1):
        cur = [j]
        for i, ach in enumerate(a, 1):
            cur.append(min(prev[i] + 1, cur[i - 1] + 1, prev[i - 1] + (ach != ch)))
        if min(cur) > 1:
            return False
        prev = cur
    return prev[-1] <= 1


def fuzzy(a, b):
    """None, 'weak' or 'strong' match between two word tokens."""
    if a == b:
        return "exact"
    if min(len(a), len(b)) < 5 or abs(len(a) - len(b)) > 1:
        return None
    long, short = (a, b) if len(a) > len(b) else (b, a)
    if len(long) == len(short) + 1 and long.startswith(short) and long[-1] == "s":
        return None
    if short.startswith(long) and len(long) >= 5:
        return "strong"
    if edit1(a, b):
        return "strong" if min(len(a), len(b)) >= 6 else "weak"
    return None


def eligible(e, req):
    a = e.get("attributes") or {}
    if e.get("owner") != req.get("user"):
        return False
    if a.get("pinned") or a.get("superseded_by") or a.get("resolved_at"):
        return False
    if a.get("epistemic_status") in ("superseded", "archived"):
        return False
    if a.get("type") == "open_question":
        return False
    sc = a.get("scope") or []
    if "user:universal" in sc:
        return False
    want = req.get("scope") or []
    if want and sc and not any(x.startswith("domain:") and x in want for x in sc):
        return False
    return True


def answer(case):
    req = case["request"]
    events = case["events"]
    q = req.get("query") or ""
    qw = set(words(q))
    k = min(req.get("budget", {}).get("top_k", 10), 10)
    if not qw:
        return []

    strong, body, phrases = [], [], []
    for e in events:
        a = e.get("attributes") or {}
        aliases = [str(x) for x in (a.get("aliases") or [])]
        canon = str(a.get("canonical_name") or "").replace("_", " ")
        st = set()
        for phrase in aliases + [canon]:
            if any(t.isdigit() for t in re.findall(r"[a-z0-9]+", phrase)):
                continue
            st.update(w for w in words(phrase) if len(w) > 1)
        b = set(words(str(e.get("content") or "")))
        if not a:
            for w in qw:
                syn = SYNONYMS.get(w, "").split()
                if syn and any(s in b for s in syn):
                    st.add(w)
                    st.update(syn)
            st.update(w for w in qw if w in b)
        strong.append(st)
        body.append(b)
        phrases.append([p.lower() for p in aliases + [canon] if len(p) >= 4])

    df = Counter()
    for s, b in zip(strong, body):
        df.update(s | b)
    n = len(events)
    ok = [eligible(e, req) for e in events]
    scores = [0.0] * n
    strong_hits = [False] * n
    exact_hits = [set() for _ in range(n)]
    low_q = q.lower()
    for i in range(n):
        for p in phrases[i]:
            if " " in p and p in low_q:
                scores[i] += 4.0
                strong_hits[i] = True
        for w in qw:
            idf = math.log(1 + n / (1 + df[w]))
            if w in strong[i]:
                scores[i] += 3.0 * idf
                strong_hits[i] = True
                exact_hits[i].add(w)
                continue
            best = None
            for t in strong[i]:
                kind = fuzzy(w, t)
                if kind == "strong":
                    best = kind
                    break
                if kind == "weak" and best is None:
                    best = kind
            if best == "strong":
                scores[i] += 2.0 * idf
                strong_hits[i] = True
            elif best == "weak":
                scores[i] += 0.8 * idf
            elif w in body[i]:
                scores[i] += 0.6 * idf
            elif any(fuzzy(w, t) == "weak" for t in body[i] if len(t) >= 5):
                scores[i] += 0.25 * idf

    by_id = {e.get("id"): i for i, e in enumerate(events)}
    for i, e in enumerate(events):
        if scores[i] <= 0:
            continue
        a = e.get("attributes") or {}
        targets = a.get("superseded_by") or (a.get("participants") or [])
        if isinstance(targets, str):
            targets = [targets]
        for tid in targets or []:
            j = by_id.get(tid)
            if j is not None and ok[j] and scores[j] < scores[i] * 0.8:
                scores[j] = scores[i] * 0.8
                strong_hits[j] = strong_hits[j] or strong_hits[i]

    ranked = sorted((i for i in range(n) if ok[i]), key=lambda i: (-scores[i], events[i].get("sequence", 0)))
    if not ranked:
        return []
    best = ranked[0]
    if not strong_hits[best] or scores[best] < 2.5:
        return []
    # A terse keyword query needs a distinctive alias that is not also the
    # label of an ineligible belief (pinned decision, old fact, etc.).
    if not INTENT.intersection(re.findall(r"[a-z0-9]+", low_q)):
        phrase_hit = any(" " in p and p in low_q for p in phrases[best])
        if not phrase_hit and any(any(w in strong[j] for j in range(n) if not ok[j]) for w in exact_hits[best]):
            return []
    return [events[i]["id"] for i in ranked[:k]]


def main():
    args = sys.argv[1:]
    path = args[0] if args else (glob.glob("/input/*.in") or [None])[0]
    if not path:
        return
    with open(path, encoding="utf-8") as f:
        case = json.load(f)
    out_path = args[1] if len(args) > 1 else "/output/" + os.path.basename(path).replace(".in", ".out")
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(answer(case), f, separators=(",", ":"))


if __name__ == "__main__":
    main()
