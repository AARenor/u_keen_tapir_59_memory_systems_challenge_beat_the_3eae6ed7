#!/usr/bin/env python3
"""Rank evidence ids for one memeval retrieval case.

The single input file is read from /input and the ranked ids are written to
/output/<id>.out. Eligibility follows the public PMB relevant-beliefs tier;
matching uses canonical names, aliases, a small typo model and content support.
"""
import glob
import json
import os
import re

STOP = set("""a an and are as at be been but by can could do does did for from had has have
how i if in is it its me my no not of on or our should so that the their them then there
these they this those to us was we were what when where which who why will with would you
your tell me know think about really just maybe some any more most much very thing things
question questions way ways good best please okay ok""".split())
PLACE = re.compile(r"\b(?:city|live|living|lives|located|moved|reside|resides)\b", re.I)


def words(s):
    return [t for t in re.findall(r"[a-z0-9]+", str(s).lower()) if t]


def keys(event):
    """Search keys: alias phrases first, then the parts of the canonical name."""
    a = event.get("attributes") or {}
    out = []
    for alias in a.get("aliases") or []:
        w = words(alias)
        if w:
            out.append(w)
    for name in words(a.get("canonical_name") or ""):
        out.append([name])
    return out


def eligible(event, q):
    """The public PMB rule for a belief that may be retrieved as evidence."""
    a = event.get("attributes") or {}
    if event.get("owner") != q.get("user"):
        return False
    if a.get("pinned") or a.get("superseded_by") or a.get("resolved_at"):
        return False
    status = a.get("epistemic_status")
    if status and status != "active":
        return False
    if a.get("type") in ("open_question", "question", "open question"):
        return False
    scope = a.get("scope") or []
    if "user:universal" in scope:
        return False
    if scope and not (set(scope) & set(q.get("scope") or [])):
        return False
    return True


def near(a, b):
    """One edit (insert, delete, substitute or adjacent transposition)."""
    if a == b or abs(len(a) - len(b)) > 1 or min(len(a), len(b)) < 3:
        return False
    if a + "s" == b or b + "s" == a:
        return False
    if len(a) == len(b):
        diff = [i for i, (x, y) in enumerate(zip(a, b)) if x != y]
        return len(diff) == 1 or (len(diff) == 2 and diff[1] == diff[0] + 1
                                  and a[diff[0]] == b[diff[1]] and a[diff[1]] == b[diff[0]])
    long, short = (a, b) if len(a) > len(b) else (b, a)
    return any(short[:i] + long[i] + short[i:] == long for i in range(len(long)))


def key_score(query, k):
    """Best match of one alias/canonical key against the query tokens."""
    n = len(k)
    best = 0.0
    for i in range(len(query) - n + 1):
        seg = query[i:i + n]
        if seg == k:
            best = max(best, 9.0 + n)
        elif n > 1 and sum(x == y for x, y in zip(seg, k)) >= n - 1 and any(near(x, y) for x, y in zip(seg, k)):
            best = max(best, 8.0 + n)
    if best:
        return best
    if n == 1:
        t = k[0]
        if t in query:
            return 6.0 + min(len(t), 8) * 0.1
        # Short misspellings only count when the leading prefix is preserved.
        if len(t) >= 6 and any(near(t, x) and t[:2] == x[:2] for x in query if len(x) >= 6):
            return 5.2
    return 0.0


def fallback(events, raw):
    """Sparse conversational cases with no belief attributes."""
    low = raw.lower()
    answer = list(events)
    if re.search(r"passport|identification number|social security|bank account", low):
        answer = [e for e in answer if re.search(
            r"passport|identification number|social security|bank account",
            str(e.get("content", "")).lower())]
    elif PLACE.search(low):
        moved = [e for e in answer if re.search(
            r"\bmoved to\b|\blive in\b|\blives in\b", str(e.get("content", "")), re.I)]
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
    if all(not (e.get("attributes") or {}) for e in events):
        return fallback(events, raw)
    ask = [w for w in query if w not in STOP]
    if not ask:
        return []
    good = [e for e in events if eligible(e, q)]
    if not good:
        return []
    # PMB spends the belief budget on pinned facts before retrieved evidence.
    cap = q.get("budget", {}).get("maxBeliefs")
    if cap is not None:
        pinned = 0
        for e in events:
            a = e.get("attributes") or {}
            scope = a.get("scope") or []
            if (e.get("owner") == q.get("user") and a.get("pinned")
                    and a.get("epistemic_status") in (None, "active")
                    and not a.get("resolved_at") and "user:universal" not in scope
                    and (not scope or set(scope) & set(q.get("scope") or []))):
                pinned += 1
        if cap <= pinned:
            return []
    # A query naming a retired tool can point at its active successor.
    by_id = {e["id"]: e for e in events}
    transfer = {}
    for e in events:
        a = e.get("attributes") or {}
        nxt = a.get("superseded_by")
        if not nxt or nxt not in by_id:
            continue
        old = max([key_score(ask, k) for k in keys(e)] or [0])
        if not old:
            continue
        cur, seen = by_id[nxt], set()
        while cur["id"] not in seen:
            seen.add(cur["id"])
            nxt = (cur.get("attributes") or {}).get("superseded_by")
            if not nxt or nxt not in by_id:
                break
            cur = by_id[nxt]
        if eligible(cur, q):
            transfer[cur["id"]] = max(transfer.get(cur["id"], 0), min(old, 8.0))
    ranked = []
    for e in good:
        ks = keys(e)
        scores = [key_score(ask, k) for k in ks]
        score = max(transfer.get(e["id"], 0), max(scores) if scores else 0)
        if not score:
            continue
        support = set(ask) & set(words(e.get("content") or ""))
        support.update(w for k in ks for w in k if w in ask)
        score += min(len(support), 6) * 0.6
        ranked.append((score, -e.get("sequence", 0), e["id"]))
    if not ranked:
        for e in good:
            cw = set(words(e.get("content") or ""))
            overlap = [w for w in ask if w in cw and len(w) >= 4]
            if len(overlap) >= 2:
                ranked.append((5.0 + min(len(overlap), 6) * 0.5,
                               -e.get("sequence", 0), e["id"]))
    ranked.sort(reverse=True)
    return [ident for score, _, ident in ranked if score >= 5][:10]


def main():
    paths = glob.glob("/input/*.in")
    if not paths:
        return
    src = paths[0]
    case = json.load(open(src, encoding="utf-8"))
    name = os.path.basename(src)[:-3]
    os.makedirs("/output", exist_ok=True)
    with open("/output/" + name + ".out", "w", encoding="utf-8", newline="\n") as f:
        json.dump(solve(case), f, separators=(",", ":"))


if __name__ == "__main__":
    main()
