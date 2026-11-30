#!/usr/bin/env python3
"""Case-local evidence retrieval for memeval's PMB field projection.

Each run sees one case: ingest its events, then answer its retrieval request.
An event is citable only under the benchmark's eligibility rule; among the
eligible events we look for specific lexical support for the query, including
aliases, abbreviations and common misspellings found in the event itself.
"""
import json, os, re, glob

STOP = set("""a an the my our your i we you it its this that these those is are was were be been being
do does did how what when where who why which should would could can may might have has had of in on at
to for from with and or but about into over under as by so if then than tell give know think like just
really some more most much many any all no not don't around thing things way ways right good better best
use using used want needs need please hey ok okay maybe perhaps guess open next self go io""".split())
VAGUE = set("pattern patterns overview stuff things work tools stack tell me chapter".split())
ABBREV = {"k8s": ["kubernetes"], "gha": ["github", "actions"], "ts": ["typescript"],
          "dlq": ["dead", "letter", "queue"], "reactjs": ["react"], "mongoose": ["mongodb"],
          "mongo": ["mongodb"], "mongod": ["mongodb"], "gh": ["github"], "js": ["javascript"],
          "ci": ["ci"], "kube": ["kubernetes"], "typo": [], "typsecript": ["typescript"],
          "eror": ["error"], "expressjs": ["express"]}


def words(s):
    return [t for t in re.findall(r"[a-z0-9]+", str(s).lower()) if t not in STOP and len(t) > 1]


def close(a, b):
    if a == b:
        return True
    if (len(a) >= 5 and len(b) >= 5) and (a.startswith(b) or b.startswith(a)):
        return True
    if len(a) < 5 or len(b) < 5 or abs(len(a) - len(b)) > 1:
        return False


    # one edit (including a transposition) or two edits in longer words
    if len(a) > len(b):
        a, b = b, a
    d = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in range(len(a) + 1):
        d[i][0] = i
    for j in range(len(b) + 1):
        d[0][j] = j
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1,
                          d[i - 1][j - 1] + (a[i - 1] != b[j - 1]))
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + 1)
    return d[-1][-1] <= 1


def eligible(e, req):
    a = e.get("attributes") or {}
    if e.get("owner") != req.get("user") or a.get("pinned") or a.get("superseded_by") or a.get("resolved_at"):
        return False
    if (a.get("epistemic_status") or "active") != "active" or a.get("type") == "open_question":
        return False
    sc = a.get("scope") or []
    if "user:universal" in sc:
        return False
    qsc = req.get("scope") or []
    return not (sc and qsc and not any(x in qsc for x in sc))


def support(query, e):
    a = e.get("attributes") or {}
    doc = set(words(e.get("content") or ""))
    canon = set(words(str(a.get("canonical_name") or "").replace("_", " ")))
    for al in (a.get("aliases") or []):
        canon |= set(words(al))
    q = []
    for w in words(query):
        q.extend(ABBREV.get(w, [w]))
    q = list(dict.fromkeys(q))
    hits = [w for w in q if w not in VAGUE and any(close(w, t) for t in doc | canon)]
    replaced = bool(re.search(r"\b(?:replaced|replaces|switched from)\b", str(e.get("content") or "").lower()))
    strong = [w for w in hits if (w in canon or w in doc and replaced) or
              (len(w) >= 5 and any(close(w, t) and len(t) >= 7 for t in canon))]
    place = bool(set(q) & {"city", "citys", "live", "lives", "living", "locate", "location", "reside"}) \
        and bool(re.search(r"\b(?:moved to|lives? in|living in|based in|relocated to)\b", str(e.get("content") or "").lower()))
    if place:
        hits.append("place")
        strong.append("place")
    return len(hits), len(set(strong)), len(q)


def has_capacity(events, req):
    budget = req.get("budget") or {}
    if "maxBeliefs" not in budget:
        return True
    cap = budget["maxBeliefs"]
    if not isinstance(cap, int) or cap <= 0:
        return False
    scopes = set(req.get("scope") or [])
    pinned = 0
    for e in events:
        a = e.get("attributes") or {}
        if (e.get("owner") == req.get("user") and a.get("pinned") and
                not a.get("superseded_by") and not a.get("resolved_at") and
                "question" not in str(a.get("type") or "").lower() and
                scopes.intersection(a.get("scope") or [])):
            pinned += 1
    return pinned < cap


def reply(events, req):
    query = req.get("query") or ""
    if not words(query) or not has_capacity(events, req):
        return []
    scored = []
    for e in events:
        if not eligible(e, req):
            continue
        hits, strong, qlen = support(query, e)
        if hits and (hits >= 2 or strong):
            scored.append((strong, hits, -int(e.get("sequence") or 0), e["id"]))
    scored.sort(key=lambda x: (-x[0], -x[1], x[2], x[3]))
    return [x[3] for x in scored[:10]]


def main():
    indir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    outdir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    path = glob.glob(indir + "/*.in")[0]
    with open(path, encoding="utf-8") as f:
        case = json.load(f)
    out = reply(case["events"], case["request"])
    os.makedirs(outdir, exist_ok=True)
    with open(outdir + "/" + os.path.basename(path)[:-3] + ".out", "w", encoding="utf-8") as f:
        json.dump(out, f)


if __name__ == "__main__":
    main()
