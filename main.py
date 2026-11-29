#!/usr/bin/env python3
"""Eligibility-aware PMB retrieval: guarded aliases, budget, supersession, relations."""
import glob
import json
import os
import re
STOP = set("""a an and are as at be been but by can could do does did for from had has have
how i if in is it its me my no not of on or our should so that the their them then there
these they this those to us was we were what when where which who why will with would you
your tell me know think about really just maybe some any more most much very thing things
question questions way ways good best please okay ok""".split())
PLACE = re.compile(r"\b(?:city|live|living|lives|located|moved|reside|resides|town)\b", re.I)
def words(s):
    return [t for t in re.findall(r"[a-z0-9]+", str(s).lower()) if t]
def attrs(e):
    return e.get("attributes") or {}
def keys(e):
    a = attrs(e)
    out = []
    for alias in a.get("aliases") or []:
        w = words(alias)
        if w:
            out.append((w, 1.0))
    n = words(a.get("canonical_name") or "")
    if n:
        out.append((n, 0.7))
    return out
def near(a, b):
    if a == b or min(len(a), len(b)) < 2 or abs(len(a) - len(b)) > 1:
        return False
    p = min(2, len(a), len(b))
    if a[:p] != b[:p]:
        return False
    if len(a) == len(b):
        diff = [i for i, (x, y) in enumerate(zip(a, b)) if x != y]
        return len(diff) == 1 or (len(diff) == 2 and diff[1] == diff[0] + 1
                                  and a[diff[0]] == b[diff[1]]
                                  and a[diff[1]] == b[diff[0]])
    long, short = (a, b) if len(a) > len(b) else (b, a)
    return any(short[:i] + long[i] + short[i:] == long for i in range(len(long)))
def key_score(query, k, weight):
    n = len(k)
    if not n:
        return 0.0
    best = 0.0
    for i in range(len(query) - n + 1):
        seg = query[i:i + n]
        if seg == k:
            best = max(best, 9.0 + n)
        elif n > 1 and sum(x == y for x, y in zip(seg, k)) >= n - 1 and all(
                x == y or near(x, y) for x, y in zip(seg, k)):
            best = max(best, 7.0 + n)
    if best:
        return best * weight
    if n == 1:
        t = k[0]
        if t in query:
            return 7.0 * weight
        if len(t) >= 3 and any(near(t, x) for x in query):
            return 5.5 * weight
    elif all(t in query for t in k):
        return 7.0 * weight
    return 0.0
def eligible(e, q):
    a = attrs(e)
    if e.get("owner") != q.get("user"):
        return False
    if a.get("pinned") or a.get("superseded_by") or a.get("resolved_at"):
        return False
    if a.get("epistemic_status") not in (None, "active"):
        return False
    if a.get("type") in ("open_question", "question", "open question"):
        return False
    scope = a.get("scope") or []
    if "user:universal" in scope:
        return False
    if scope and not (set(scope) & set(q.get("scope") or [])):
        return False
    return True
def pinned_count(events, q):
    n = 0
    for e in events:
        a = attrs(e)
        scope = a.get("scope") or []
        if (e.get("owner") == q.get("user") and a.get("pinned")
                and a.get("type") != "open_question"
                and not a.get("superseded_by") and not a.get("resolved_at")
                and scope and "user:universal" not in scope
                and set(scope) & set(q.get("scope") or [])):
            n += 1
    return n
def fallback(events, raw):
    low = raw.lower()
    answer = list(events)
    if re.search(r"passport|identification number|social security|bank account", low):
        answer = [e for e in answer if re.search(
            r"passport|identification number|social security|bank account",
            str(e.get("content", "")).lower())]
    elif PLACE.search(low):
        moved = [e for e in answer if re.search(
            r"\bmoved to\b|\blive in\b|\blives in\b",
            str(e.get("content", "")), re.I)]
        if moved:
            answer = moved
    return [e["id"] for e in answer[:10]]
def solve(case):
    q = case["request"]
    raw = q.get("query") or ""
    query = words(raw)
    events = case.get("events") or []
    if not query or not events:
        return []
    if all(not attrs(e) for e in events):
        return fallback(events, raw)
    ask = [w for w in query if w not in STOP]
    if not ask:
        return []
    good = [e for e in events if eligible(e, q)]
    if not good:
        return []
    cap = (q.get("budget") or {}).get("maxBeliefs")
    slots = 10 if cap is None else max(0, int(cap) - pinned_count(events, q))
    if not slots:
        return []
    by_id = {e["id"]: e for e in events}
    score = {}
    for e in good:
        base = max([key_score(ask, k, w) for k, w in keys(e)] or [0.0])
        if base >= 5:
            support = set(ask) & set(words(e.get("content") or ""))
            score[e["id"]] = base + min(len(support), 5) * 0.6
    for e in events:
        nxt = attrs(e).get("superseded_by")
        if not nxt or nxt not in by_id:
            continue
        old = score.get(e["id"], 0.0) or max([key_score(ask, k, w) for k, w in keys(e)] or [0.0])
        if old < 5:
            continue
        cur, seen = by_id[nxt], set()
        while cur["id"] not in seen:
            seen.add(cur["id"])
            nxt = attrs(cur).get("superseded_by")
            if not nxt or nxt not in by_id:
                break
            cur = by_id[nxt]
        if eligible(cur, q):
            score[cur["id"]] = max(score.get(cur["id"], 0.0), min(old, 8.0))
    for e in good:
        parts = attrs(e).get("participants") or []
        if not parts:
            continue
        best = max([score.get(p, 0.0) for p in parts if p in by_id] or [0.0])
        if score.get(e["id"], 0.0) >= 5 and best < 5:
            for p in parts:
                peer = by_id.get(p)
                if peer and eligible(peer, q) and not attrs(peer).get("pinned"):
                    score[peer["id"]] = max(score.get(peer["id"], 0.0), 6.0)
        elif best >= 5:
            score[e["id"]] = max(score.get(e["id"], 0.0), best - 0.5)
    if not score:
        for e in good:
            cw = set(words(e.get("content") or ""))
            overlap = [w for w in ask if w in cw and len(w) >= 4]
            if len(overlap) >= 3 or (len(overlap) == 2 and max(map(len, overlap)) >= 7):
                score[e["id"]] = 4.6 + min(len(overlap), 5) * 0.6
    ranked = sorted(((v, -(e.get("sequence") or 0), e["id"])
                     for e in good if (v := score.get(e["id"], 0.0)) >= 5.0),
                    reverse=True)
    return [ident for _, _, ident in ranked[:min(slots, 10)]]
def main():
    paths = glob.glob("/input/*.in")
    if not paths:
        return
    src = paths[0]
    with open(src, encoding="utf-8") as f:
        case = json.load(f)
    name = os.path.basename(src)[:-3]
    os.makedirs("/output", exist_ok=True)
    with open("/output/" + name + ".out", "w", encoding="utf-8", newline="\n") as f:
        json.dump(solve(case), f, separators=(",", ":"))
if __name__ == "__main__":
    main()
