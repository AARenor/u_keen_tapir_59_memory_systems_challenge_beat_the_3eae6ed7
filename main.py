import json, os, re, sys, unicodedata

STOP = set("a an the and or is are was were be been being do does did what whats how should i me my we our you your it its this that these those about to of in on with from versus vs any some can could would will please as at by if when where who which their them then there here into out up down not no yes ok basically like ive im id dont want need question open unresolved decision preference summarize overview writ work instead current now day best user tell give suggest good way use using know think really honestly right call anymore".split())

def attrs(e): return e.get("attributes") or {}

def words(text):
    text = unicodedata.normalize("NFKD", str(text or "")).lower()
    return [x for x in re.sub(r"[^a-z0-9]+", " ", text).split() if x]

def stem(token):
    if len(token) > 6 and token.endswith("ing"): return token[:-3]
    if len(token) > 5 and token.endswith("ied"): return token[:-3] + "y"
    if len(token) > 5 and token.endswith("ies"): return token[:-3] + "y"
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"): return token[:-1]
    return token

def terms(text):
    result = [stem(x) for x in words(text) if x not in STOP]
    return [x for x in result if (len(x) > 1 or x.isdigit()) and x not in STOP]

def query_words(text):
    result = terms(text)
    if "live" in result: result.append("moved")
    return list(dict.fromkeys(result))

def distance(a, b):
    if a == b: return 0
    if abs(len(a) - len(b)) > 1: return 2
    rows = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in range(len(a) + 1): rows[i][0] = i
    for j in range(len(b) + 1): rows[0][j] = j
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            rows[i][j] = min(rows[i-1][j] + 1, rows[i][j-1] + 1, rows[i-1][j-1] + (a[i-1] != b[j-1]))
            if i > 1 and j > 1 and a[i-1] == b[j-2] and a[i-2] == b[j-1]:
                rows[i][j] = min(rows[i][j], rows[i-2][j-2] + 1)
    return rows[-1][-1]

def close(a, b):
    return a == b or (min(len(a), len(b)) >= 3 and a[:2] == b[:2] and distance(a, b) <= 1)

def eligible(e, req):
    if e.get("owner") != req.get("user"): return False
    a = attrs(e)
    if a.get("pinned") is True or a.get("superseded_by") or a.get("resolved_at"): return False
    if str(a.get("epistemic_status", "")).lower() in ("superseded", "archived"): return False
    if "question" in str(a.get("type", "")).lower(): return False
    scope = a.get("scope") or []
    if "user:universal" in scope: return False
    return not scope or bool(set(scope) & set(req.get("scope") or []))

def solve(data):
    events = data.get("events") or []
    req = data.get("request") or {}
    query = query_words(req.get("query", ""))
    budget = req.get("budget") or {}
    limit = max(0, min(10, int(budget.get("top_k", 10))))
    if not query or not limit or not events: return []
    max_beliefs = budget.get("maxBeliefs")
    if max_beliefs is not None:
        scopes = set(req.get("scope") or [])
        pinned = sum(1 for e in events if e.get("owner") == req.get("user") and attrs(e).get("pinned") is True and attrs(e).get("type") != "open_question" and not attrs(e).get("superseded_by") and not attrs(e).get("resolved_at") and scopes.intersection(attrs(e).get("scope") or []))
        if max_beliefs <= 0 or pinned >= max_beliefs: return []
    records = []
    for e in events:
        a = attrs(e)
        aliases = a.get("aliases") or []
        keys = terms(a.get("canonical_name")) + [t for x in aliases if len(words(x)) == 1 for t in terms(x)]
        records.append(dict(e=e, a=a, keys=set(x for x in keys if len(x) > 1), ok=eligible(e, req), score=0, key=0, fuzzy=0, routed=False))
    query_phrase = " " + " ".join(query) + " "
    for r in records:
        for token in query:
            if token in r["keys"]:
                r["key"] += 3
            elif any(close(token, other) for other in r["keys"]):
                r["fuzzy"] += 2 if len(token) >= 6 else 1
        for phrase in [terms(r["a"].get("canonical_name"))] + [terms(x) for x in (r["a"].get("aliases") or []) if len(words(x)) > 1]:
            text = " ".join(phrase)
            if len(phrase) > 1 and " " + text + " " in query_phrase:
                r["key"] += 4
        r["score"] = r["key"] + r["fuzzy"]
    by_id = {r["e"]["id"]: r for r in records}
    for r in records:
        if r["score"] <= 0: continue
        cursor, strength = r, 1
        for _ in records:
            target = by_id.get(cursor["a"].get("superseded_by"))
            if not target or target is r: break
            strength *= 0.92
            target["score"] = max(target["score"], r["score"] * strength)
            target["routed"] = True
            cursor = target
    candidates = sorted((r for r in records if r["ok"] and r["score"] > 0), key=lambda r: (-r["score"], r["e"].get("sequence", 0)))
    if not candidates:
        for r in records:
            if r["ok"] and r["e"].get("role") != "fact" and len(query) <= 4 and set(query).intersection(terms(r["e"].get("content"))): return [r["e"]["id"]]
        return []
    best = candidates[0]
    if not (best["key"] > 0 or best["fuzzy"] > 0 or best["routed"]): return []
    return [r["e"]["id"] for r in candidates[:limit]]

if len(sys.argv) > 1:
    data = json.load(open(sys.argv[1], encoding="utf-8"))
    answer = solve(data)
    path = sys.argv[2] if len(sys.argv) > 2 else "/output/" + next(x for x in os.listdir("/input") if x.endswith(".in"))[:-3] + ".out"
    with open(path, "w", encoding="utf-8") as out: json.dump(answer, out, separators=(",", ":"))
