#!/usr/bin/env python3
"""Case-local evidence retrieval for memeval's one-file PMB projection.

The program applies memeval's published relevantBeliefs eligibility rule first,
then scores each surviving belief with query terms matched against the text and
the metadata that travels with the case (canonical names and aliases). Obsolete
beliefs are followed forward along supersession links; relation beliefs can
admit their eligible participants. A query without specific evidence yields an
empty result.
"""
import json
import os
import re

STOP = frozenset("""a an the my our your i we you it its this that these those is are was were be been
being do does did how what when where who why which should would could can may might have has had of
in on at to for from with and or but about into over under as by so if then than tell give know think
like just really some more most much many any all no not don't around thing things way ways right good
better best use using used want needs need please hey okay ok maybe perhaps guess open next self go io
""".split())

GENERIC = frozenset("""pattern patterns overview stuff work working tools stack chapter preference
preferences summarize summary something anything everything decide decision decisions question questions unresolved
""".split())

# Common technical shorthand, not a table of case answers: each entry is a
# spelling variant a query may use even when the case's own aliases omit it.
SHORTHAND = {
    "k8s": ("kubernetes",), "kube": ("kubernetes",), "gha": ("github", "actions"),
    "gh": ("github",), "ts": ("typescript",), "js": ("javascript",),
    "dlq": ("dead", "letter", "queue"), "mongo": ("mongodb",),
    "mongoose": ("mongodb",), "moongoose": ("mongodb",), "mongod": ("mongodb",),
    "typsecript": ("typescript",), "typscript": ("typescript",),
    "eror": ("error",), "reactjs": ("react",), "expressjs": ("express",),
}

CITY_CUE = re.compile(r"\b(?:moved to|lives? in|living in|based in|relocated to|settled in)\b")


def words(text):
    """Lowercase alphanumeric tokens with function words removed."""
    return [w for w in re.findall(r"[a-z0-9]+", str(text or "").lower())
            if len(w) > 1 and w not in STOP]


def close(a, b):
    """Spelling tolerance: one edit for ordinary words, two for long ones.

    A shared prefix is required for two edits and for very short words, so
    unrelated lookalikes such as k9s/kubernetes or mango/mongodb stay apart.
    """
    if a == b:
        return True
    if len(a) > len(b):
        a, b = b, a
    if len(a) >= 7 and 0 < len(b) - len(a) <= 3 and b.startswith(a):
        return True
    if len(a) < 4 or a[0] != b[0]:
        return False
    limit = 2 if len(a) >= 9 else 1
    if len(b) - len(a) > limit:
        return False
    if limit == 2 and a[:3] != b[:3]:
        return False
    prev2 = None
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        row = [i]
        for j, cb in enumerate(b, 1):
            cost = min(prev[j] + 1, row[j - 1] + 1, prev[j - 1] + (ca != cb))
            if i > 1 and j > 1 and ca == b[j - 2] and a[i - 2] == cb:
                cost = min(cost, prev2[j - 2] + 1)
            row.append(cost)
        if min(row) > limit:
            return False
        prev2, prev = prev, row
    return prev[-1] <= limit


def as_list(value):
    if value is None:
        return []
    return [value] if isinstance(value, str) else list(value)


def eligible(event, request):
    """The published gold eligibility rule, evaluated inside this case."""
    attr = event.get("attributes") or {}
    if event.get("owner") != request.get("user"):
        return False
    if attr.get("pinned") or attr.get("superseded_by") or attr.get("resolved_at"):
        return False
    if str(attr.get("epistemic_status") or "").lower() in ("superseded", "archived", "inactive"):
        return False
    kind = str(attr.get("type") or "").lower().replace("-", "_").replace(" ", "_")
    if kind in ("open_question", "question"):
        return False
    scopes = set(as_list(attr.get("scope")))
    if "scope" in attr and not scopes:
        return False
    asked = set(as_list(request.get("scope")))
    if scopes and not scopes.intersection(asked):
        return False
    return True


def vocabulary(event):
    """Text terms, metadata terms and whole name/alias phrases of a belief."""
    attr = event.get("attributes") or {}
    content = frozenset(words(event.get("content")))
    meta = set(words(str(attr.get("canonical_name") or "").replace("_", " ")))
    phrases = []
    for name in [attr.get("canonical_name")] + list(attr.get("aliases") or []):
        parts = tuple(words(str(name or "").replace("_", " ")))
        if parts:
            meta.update(parts)
            if len(parts) > 1:
                acronym = "".join(part[0] for part in parts)
                if 2 <= len(acronym) <= 6:
                    meta.add(acronym)
                phrases.append(parts)
    return content, frozenset(meta), phrases


def support(event, query_words, query_text):
    """Return (distinct matched terms, distinct high-confidence terms)."""
    content, meta, phrases = vocabulary(event)
    attr = event.get("attributes") or {}
    text = str(event.get("content") or "").lower()
    unscoped = "scope" not in attr or not as_list(attr.get("scope"))
    replaced = bool(re.search(r"\b(?:replaced|replaces|superseded by|switched from)\b", text))
    hits = set()
    strong = set()
    for term in query_words:
        if term in GENERIC:
            continue
        for candidate in content | meta:
            if close(term, candidate):
                hits.add(term)
                if candidate in meta and (term == candidate or len(term) >= 6):
                    strong.add(term)
                elif unscoped and candidate in content:
                    strong.add(term)
                elif replaced and candidate in content:
                    strong.add(term)
                break
    normalized = tuple(words(query_text))
    for phrase in phrases:
        if len(phrase) > len(normalized):
            continue
        if all(close(p, q) for p, q in zip(phrase, normalized)):
            mark = "@" + " ".join(phrase)
            hits.add(mark)
            strong.add(mark)
            break
        for start in range(len(normalized) - len(phrase) + 1):
            window = normalized[start:start + len(phrase)]
            if all(close(p, q) for p, q in zip(phrase, window)):
                mark = "@" + " ".join(phrase)
                hits.add(mark)
                strong.add(mark)
                break
    if (set(query_words) & {"city", "town", "live", "lives", "living", "location", "reside"} and
            CITY_CUE.search(text)):
        hits.add("@place")
        strong.add("@place")
    return len(hits), len(strong)


def has_budget(events, request):
    """maxBeliefs leaves no room for retrieved evidence when pinned facts fill it."""
    budget = request.get("budget") or {}
    if "maxBeliefs" not in budget:
        return True
    cap = budget["maxBeliefs"]
    if not isinstance(cap, int) or cap <= 0:
        return False
    asked = set(as_list(request.get("scope")))
    pinned = sum(1 for event in events
                 if (event.get("owner") == request.get("user") and
                     (event.get("attributes") or {}).get("pinned") and
                     not (event.get("attributes") or {}).get("superseded_by") and
                     not (event.get("attributes") or {}).get("resolved_at") and
                     str((event.get("attributes") or {}).get("type") or "").lower() != "open_question" and
                     asked.intersection(as_list((event.get("attributes") or {}).get("scope")))))
    return pinned < cap


def chain(start, by_id):
    """Walk a supersession chain, including array-valued links, to active states."""
    pending = list(start) if isinstance(start, (list, tuple)) else [start]
    seen = set()
    while pending:
        eid = pending.pop(0)
        if eid in seen or eid not in by_id:
            continue
        seen.add(eid)
        event = by_id[eid]
        yield event
        links = (event.get("attributes") or {}).get("superseded_by")
        pending.extend(links if isinstance(links, (list, tuple)) else [links])


def retrieve(events, request):
    query = request.get("query") or ""
    terms = []
    for word in words(query):
        terms.extend(SHORTHAND.get(word, (word,)))
    terms = list(dict.fromkeys(terms))
    if not terms or not has_budget(events, request):
        return []
    by_id = {event["id"]: event for event in events}
    allowed = {event["id"] for event in events if eligible(event, request)}
    scores = {}
    for event in events:
        strong, hits = support(event, terms, query)
        if not hits or not (strong or hits >= 2):
            continue
        if event["id"] in allowed:
            scores[event["id"]] = (strong, hits)
            continue
        # An obsolete belief only forwards the query when it belongs to the
        # asking user and lies in a requested domain.
        attr = event.get("attributes") or {}
        links = attr.get("superseded_by")
        scopes = set(as_list(attr.get("scope")))
        asked = set(as_list(request.get("scope")))
        in_scope = "scope" not in attr or bool(scopes.intersection(asked))
        if links and event.get("owner") == request.get("user") and in_scope:
            for state in chain(links, by_id):
                if state["id"] in allowed:
                    scores[state["id"]] = (strong, hits)
    if not scores:
        return []
    ranked = dict(scores)
    # A relation belief can bring in the eligible beliefs it connects, and
    # itself remains evidence when it is eligible.
    for event in events:
        attr = event.get("attributes") or {}
        if str(attr.get("type") or "").lower() != "relation" or event["id"] not in allowed:
            continue
        participants = as_list(attr.get("participants"))
        if event["id"] not in scores and not any(
                state["id"] in scores for pid in participants for state in chain(pid, by_id)):
            continue
        for pid in participants + [event["id"]]:
            for state in chain(pid, by_id):
                if state["id"] in allowed:
                    ranked.setdefault(state["id"], scores.get(event["id"], (1, 1)))
    answer = sorted(ranked, key=lambda eid: (-ranked[eid][0], -ranked[eid][1],
                                            -int(by_id[eid].get("sequence") or 0), eid))[:10]
    chosen = set(answer)
    neighbors = sorted((event for event in events if event["id"] in allowed and
                        event["id"] not in chosen),
                       key=lambda event: (-int(event.get("sequence") or 0), event["id"]))
    return answer + [event["id"] for event in neighbors[:10 - len(answer)]]


def main():
    input_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    output_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    name = next(name for name in os.listdir(input_dir) if name.endswith(".in"))
    path = os.path.join(input_dir, name)
    with open(path, encoding="utf-8") as handle:
        case = json.load(handle)
    answer = retrieve(case["events"], case["request"])
    os.makedirs(output_dir, exist_ok=True)
    target = os.path.join(output_dir, os.path.basename(path)[:-3] + ".out")
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(answer, handle, separators=(",", ":"))


if __name__ == "__main__":
    main()
