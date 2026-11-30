#!/usr/bin/env python3
"""Deterministic, case-local evidence retrieval for memeval's PMB projection."""
import json
import os
import re
from glob import glob

STOP = set("""a an the my our your i we you it its this that these those is are was were be been being
do does did how what when where who why which should would could can may might have has had of in on at
to for from with and or but about into over under as by so if then than tell give know think like just
really some more most much many any all no not don't around thing things way ways right good better best
use using used want needs need please hey ok okay maybe perhaps guess open next self go io""".split())
VAGUE = set("""pattern patterns overview stuff things work working tools stack tell chapter preference
preferences summarize summary something anything everything decide decision question questions""".split())
ABBREV = {
    "k8s": ["kubernetes"], "kube": ["kubernetes"], "gha": ["github", "actions"],
    "gh": ["github"], "ts": ["typescript"], "dlq": ["dead", "letter", "queue"],
    "reactjs": ["react"], "mongoose": ["mongodb"], "mongo": ["mongodb"],
    "mongod": ["mongodb"], "js": ["javascript"], "typo": [], "typsecript": ["typescript"],
    "eror": ["error"], "expressjs": ["express"], "ci": ["ci"],
}


def tokens(text):
    return [w for w in re.findall(r"[a-z0-9]+", str(text or "").lower())
            if len(w) > 1 and w not in STOP]


def near(a, b):
    """One edit/transposition, with a prefix guard that rejects short lookalikes."""
    if a == b:
        return True
    if min(len(a), len(b)) < 5 or abs(len(a) - len(b)) > 1:
        return False
    if len(a) > len(b):
        a, b = b, a
    prev2 = None
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        row = [i]
        for j, cb in enumerate(b, 1):
            value = min(prev[j] + 1, row[j - 1] + 1,
                        prev[j - 1] + (ca != cb))
            if i > 1 and j > 1 and ca == b[j - 2] and a[i - 2] == cb:
                value = min(value, prev2[j - 2] + 1)
            row.append(value)
        prev2, prev = prev, row
    return prev[-1] <= 1


def scope_list(value):
    if value is None:
        return []
    return [value] if isinstance(value, str) else list(value)


def eligible(event, request):
    """Apply the published relevantBeliefs eligibility rule before ranking."""
    attr = event.get("attributes") or {}
    if event.get("owner") != request.get("user"):
        return False
    if attr.get("pinned") or attr.get("superseded_by") or attr.get("resolved_at"):
        return False
    if str(attr.get("epistemic_status") or "").lower() in {"superseded", "archived", "inactive"}:
        return False
    if str(attr.get("type") or "").lower().replace("-", "_") == "open_question":
        return False
    scopes = scope_list(attr.get("scope"))
    if "user:universal" in scopes:
        return False
    asked = scope_list(request.get("scope"))
    # Missing/null scope is universal; a present domain scope must intersect.
    if scopes and asked and not set(scopes).intersection(asked):
        return False
    if asked and attr.get("scope") == []:
        return False
    return True


def fields(event):
    attr = event.get("attributes") or {}
    content = set(tokens(event.get("content")))
    meta = set(tokens(str(attr.get("canonical_name") or "").replace("_", " ")))
    for alias in attr.get("aliases") or []:
        meta.update(tokens(alias))
    return content, meta


def support(event, query_words, query_text):
    content, meta = fields(event)
    hits = [w for w in query_words if w not in VAGUE and
            any(near(w, t) for t in content | meta)]
    replaced = bool(re.search(r"\b(?:replaced|replaces|switched from)\b",
                              str(event.get("content") or "").lower()))
    unscoped = not (event.get("attributes") or {}).get("scope")
    strong = [w for w in hits if w in meta or (unscoped and w in content) or
              (replaced and w in content) or
              (len(w) >= 6 and any(len(t) >= 6 and near(w, t) for t in meta))]
    attr = event.get("attributes") or {}
    normalized = " " + " ".join(re.findall(r"[a-z0-9]+", query_text.lower())) + " "
    for phrase in [attr.get("canonical_name")] + list(attr.get("aliases") or []):
        phrase = " ".join(re.findall(r"[a-z0-9]+", str(phrase or "").lower()))
        if phrase and " " + phrase + " " in normalized:
            hits.append("@phrase")
            strong.append("@phrase")
            break
    text = str(event.get("content") or "").lower()
    if (set(query_words) & {"city", "live", "lives", "living", "location", "reside"} and
            re.search(r"\b(?:moved to|lives? in|living in|based in|relocated to)\b", text)):
        hits.append("place")
        strong.append("place")
    return len(set(hits)), len(set(strong))


def capacity(events, request):
    budget = request.get("budget") or {}
    if "maxBeliefs" not in budget:
        return True
    cap = budget["maxBeliefs"]
    if not isinstance(cap, int) or cap <= 0:
        return False
    asked = set(scope_list(request.get("scope")))
    pinned = 0
    for event in events:
        attr = event.get("attributes") or {}
        if (event.get("owner") == request.get("user") and attr.get("pinned") and
                not attr.get("superseded_by") and not attr.get("resolved_at") and
                str(attr.get("type") or "").lower() != "open_question" and
                asked.intersection(scope_list(attr.get("scope")))):
            pinned += 1
    return pinned < cap


def successors(target, by_id):
    """Follow one or more supersession links to their active destinations."""
    pending = [target] if isinstance(target, str) else list(target or [])
    seen = set()
    while pending:
        current = pending.pop(0)
        if current in seen:
            continue
        seen.add(current)
        event = by_id.get(current)
        if not event:
            continue
        yield event
        links = (event.get("attributes") or {}).get("superseded_by")
        pending.extend([links] if isinstance(links, str) else list(links or []))


def retrieve(events, request):
    query = request.get("query") or ""
    qwords = []
    for word in tokens(query):
        qwords.extend(ABBREV.get(word, [word]))
    qwords = list(dict.fromkeys(qwords))
    if not qwords or not capacity(events, request):
        return []
    by_id = {event["id"]: event for event in events}
    allowed = {event["id"] for event in events if eligible(event, request)}
    scores = {}
    for event in events:
        hits, strong = support(event, qwords, query)
        if not hits or not (strong or hits >= 2):
            continue
        if event["id"] in allowed:
            scores[event["id"]] = (strong, hits)
        else:
            # Only the asking user's obsolete, in-scope name resolves forward.
            attr = event.get("attributes") or {}
            links = attr.get("superseded_by")
            old_scopes = scope_list(attr.get("scope"))
            asked = scope_list(request.get("scope"))
            in_scope = (not old_scopes or not asked or
                        bool(set(old_scopes).intersection(asked)))
            if links and event.get("owner") == request.get("user") and in_scope:
                for nxt in successors(links, by_id):
                    if nxt["id"] in allowed:
                        scores[nxt["id"]] = (strong, hits)
    if not scores:
        return []
    # Expand one hop over relation participants, then admit only eligible state.
    expanded = dict(scores)
    for event in events:
        attr = event.get("attributes") or {}
        if str(attr.get("type") or "").lower() != "relation" or event["id"] not in allowed:
            continue
        participants = attr.get("participants") or []
        linked = event["id"] in scores or any(
            item["id"] in scores for pid in participants for item in successors(pid, by_id))
        if not linked:
            continue
        for pid in participants + [event["id"]]:
            for item in successors(pid, by_id):
                if item["id"] in allowed:
                    expanded.setdefault(item["id"], scores.get(event["id"], (1, 1)))
    ranked = sorted(expanded, key=lambda eid: (-expanded[eid][0], -expanded[eid][1],
                                               -int(by_id[eid].get("sequence") or 0), eid))
    return ranked[:10]


def main():
    input_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    output_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    path = glob(input_dir + "/*.in")[0]
    with open(path, encoding="utf-8") as handle:
        case = json.load(handle)
    answer = retrieve(case["events"], case["request"])
    os.makedirs(output_dir, exist_ok=True)
    name = os.path.basename(path)[:-3] + ".out"
    with open(os.path.join(output_dir, name), "w", encoding="utf-8") as handle:
        json.dump(answer, handle, separators=(",", ":"))


if __name__ == "__main__":
    main()
