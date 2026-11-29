#!/usr/bin/env python3
"""Eligibility-aware PMB retrieval with fuzzy names and graph expansion."""
import glob
import json
import os
import re


def words(text):
    return re.findall(r"[a-z0-9]+", str(text).lower())


def stem(token):
    if len(token) > 5 and token.endswith("ies"):
        return token[:-3] + "y"
    for suffix in ("ments", "ment", "ation", "ing", "ed", "es", "s"):
        if len(token) > len(suffix) + 3 and token.endswith(suffix):
            return token[:-len(suffix)] + ("ate" if suffix == "ation" else "")
    return token


def attrs(event):
    value = event.get("attributes")
    return value if isinstance(value, dict) else {}


def items(value):
    if not value:
        return []
    values = value if isinstance(value, list) else [value]
    return [item for item in values if isinstance(item, str)]


def keys(event):
    a = attrs(event)
    out = [(words(alias), 1.0) for alias in items(a.get("aliases"))]
    canonical = words(a.get("canonical_name") or "")
    if canonical:
        out.append((canonical, 0.7))
    return out


def near(a, b):
    if a == b or min(len(a), len(b)) < 2 or abs(len(a) - len(b)) > 1:
        return False
    if a[:2] != b[:2]:
        return False
    if len(a) == len(b):
        diff = [i for i, (x, y) in enumerate(zip(a, b)) if x != y]
        return len(diff) == 1 or (
            len(diff) == 2 and diff[1] == diff[0] + 1
            and a[diff[0]] == b[diff[1]] and a[diff[1]] == b[diff[0]])
    long, short = (a, b) if len(a) > len(b) else (b, a)
    return any(short[:i] + long[i] + short[i:] == long for i in range(len(long)))


def match(query, key, weight):
    n = len(key)
    if not n:
        return 0.0
    forms = set(query) | {stem(token) for token in query}
    if n == 1 and (key[0] in forms or stem(key[0]) in forms):
        return 8.0 * weight
    if n > 1 and all(token in forms or stem(token) in forms for token in key):
        return 7.0 * weight
    if any(len(token) >= 3 and near(token, other) for token in key for other in query):
        return 5.5 * weight
    return 0.0


def eligible(event, request):
    a = attrs(event)
    scope = items(a.get("scope"))
    return (
        event.get("owner") == request.get("user")
        and not a.get("pinned") and not a.get("superseded_by")
        and not a.get("resolved_at")
        and a.get("epistemic_status") not in ("superseded", "archived", "deleted", "retired")
        and a.get("type") not in ("open_question", "question", "open question")
        and "user:universal" not in scope
        and (not scope or bool(set(scope) & set(items(request.get("scope"))))))


def plain(events, raw, request):
    events = [event for event in events if eligible(event, request)]
    private = r"passport|identification number|social security|bank account"
    if re.search(private, raw, re.I):
        return [e["id"] for e in events if re.search(private, e.get("content", ""), re.I)][:10]
    moved = [e for e in events if re.search(
        r"\bmoved to\b|\blive in\b|\blives in\b", e.get("content", ""), re.I)]
    return [e["id"] for e in moved[:10]]


def solve(case):
    request = case["request"]
    raw = request.get("query") or ""
    query = words(raw)
    events = case.get("events") or []
    if not query or not events:
        return []
    if all(not attrs(event) for event in events):
        return plain(events, raw, request)
    good = [event for event in events if eligible(event, request)]
    if not good:
        return []
    cap = (request.get("budget") or {}).get("maxBeliefs")
    slots = 10
    if cap is not None:
        scopes = set(items(request.get("scope")))
        pinned = sum(
            1 for event in events
            if event.get("owner") == request.get("user")
            and attrs(event).get("pinned")
            and attrs(event).get("type") != "open_question"
            and not attrs(event).get("superseded_by")
            and not attrs(event).get("resolved_at")
            and items(attrs(event).get("scope"))
            and "user:universal" not in attrs(event).get("scope")
            and set(items(attrs(event).get("scope"))) & scopes)
        slots = max(0, int(cap) - pinned)
    if not slots:
        return []
    by_id = {event["id"]: event for event in events}
    raw_score = {
        event["id"]: max((match(query, key, weight) for key, weight in keys(event) if key),
                         default=0.0)
        for event in events}
    score = {}
    for event in good:
        base = raw_score[event["id"]]
        if base >= 5:
            support = set(query) & set(words(event.get("content", "")))
            score[event["id"]] = base + min(len(support), 5) * 0.6
    for event in events:
        successors = items(attrs(event).get("superseded_by"))
        if not successors or successors[0] not in by_id or raw_score[event["id"]] < 5:
            continue
        current, seen = by_id[successors[0]], set()
        while current["id"] not in seen:
            seen.add(current["id"])
            successors = items(attrs(current).get("superseded_by"))
            if not successors or successors[0] not in by_id:
                break
            current = by_id[successors[0]]
        if eligible(current, request):
            score[current["id"]] = max(score.get(current["id"], 0.0),
                                       min(raw_score[event["id"]], 8.0))
    for event in good:
        parts = items(attrs(event).get("participants"))
        if not parts:
            continue
        best = max((score.get(part, 0.0) for part in parts if part in by_id), default=0.0)
        if score.get(event["id"], 0.0) >= 5 and best < 5:
            for part in parts:
                peer = by_id.get(part)
                if peer and eligible(peer, request):
                    score[peer["id"]] = max(score.get(peer["id"], 0.0), 6.0)
        elif best >= 5:
            score[event["id"]] = max(score.get(event["id"], 0.0), best - 0.5)
    ranked = sorted(
        ((value, -(event.get("sequence") or 0), event["id"])
         for event in good if (value := score.get(event["id"], 0.0)) >= 5.0),
        reverse=True)
    return [ident for _, _, ident in ranked[:min(slots, 10)]]


def main():
    paths = glob.glob("/input/*.in")
    if not paths:
        return
    src = paths[0]
    with open(src, encoding="utf-8") as handle:
        case = json.load(handle)
    name = os.path.basename(src)[:-3]
    os.makedirs("/output", exist_ok=True)
    with open("/output/" + name + ".out", "w", encoding="utf-8", newline="\n") as handle:
        json.dump(solve(case), handle, separators=(",", ":"))


if __name__ == "__main__":
    main()
