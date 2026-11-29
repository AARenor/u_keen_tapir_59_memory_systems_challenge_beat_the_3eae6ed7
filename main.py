"""Deterministic, offline retrieval for memeval's one-file PMB projection."""

from bisect import bisect_left
import json
import os
import re
import sys
import unicodedata


STOP = set(
    "a an the and or of to in on with for is are was were be been being do does did "
    "what whats how should i me my we our you your it its this that these those as at by "
    "if when where who which their them then there here into out up down not no yes "
    "question questions open unresolved decision decisions preference preferences "
    "summarize overview work working way ways good best tell give suggest know think "
    "really use using want need next own any some all one".split()
)
GENERIC = set(
    "chapter service system project code user model data app application component "
    "architecture pattern strategy config setup layer repository frontend backend "
    "writing novel story type mode rule plan team time day option list tool handle stack write writ".split()
)
TARGETS = {"number"}
CANON = {
    "dependency": "depend",
    "depend": "depend",
    "authenticate": "auth",
    "configuration": "config",
    "configur": "config",
    "configure": "config",
    "deployment": "deploy",
    "deploy": "deploy",
    "exception": "error",
    "error": "error",
    "failure": "fail",
    "failed": "fail",
    "fails": "fail",
    "prefer": "prefer",
    "prefers": "prefer",
    "reside": "live",
    "residence": "live",
    "located": "live",
    "location": "live",
    "living": "live",
    "lives": "live",
    "mov": "live",
    "move": "live",
    "moved": "live",
    "testing": "test",
    "tests": "test",
}
WORD_RE = re.compile(r"[^a-z0-9]+")
CAMEL_RE = re.compile(r"([a-z])([A-Z])")
CONTRAST_RE = re.compile(
    r"\b(?:replaced|rather than|instead of|without|not)\s+"
    r"([a-z0-9_+.-]+(?:\s+[a-z0-9_+.-]+){0,2})",
    re.IGNORECASE,
)


def words(value):
    text = CAMEL_RE.sub(r"\1 \2", str(value or ""))
    text = unicodedata.normalize("NFKD", text).lower()
    return [part for part in WORD_RE.split(text) if part]


def stem(token):
    if len(token) > 5 and token.endswith("ies"):
        token = token[:-3] + "y"
    elif len(token) > 5 and token.endswith("ing"):
        token = token[:-3]
    elif len(token) > 4 and token.endswith("ied"):
        token = token[:-3] + "y"
    elif len(token) > 4 and token.endswith("ed"):
        token = token[:-2]
    elif len(token) > 4 and token.endswith("es"):
        token = token[:-2]
    elif len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        token = token[:-1]
    return CANON.get(token, token)


def terms(value):
    result = []
    for token in words(value):
        if token in STOP:
            continue
        token = stem(token)
        if (len(token) > 1 or token.isdigit()) and token not in STOP:
            result.append(token)
    return list(dict.fromkeys(result))

def name_forms(value, phrase):
    """Initialisms and short leading abbreviations derived from each name."""
    raw = str(value or "")
    parts = re.findall(r"[A-Za-z0-9]+", raw)
    forms = set()
    if len(phrase) > 1:
        forms.add("".join(token[0] for token in phrase))
    if len(phrase) > 1 and parts:
        first = parts[0]
        if len(first) <= 3 and first[:1].isupper():
            forms.add(first.lower())
    for part in parts:
        if len(part) > 2 and any(char.isupper() for char in part[1:]):
            pieces = re.findall(
                r"[A-Z]+(?=[A-Z][a-z]|\d|$)|[A-Z]?[a-z]+|[A-Z]+", part
            )
            acronym = "".join(piece[0] for piece in pieces).lower()
            if len(acronym) >= 2:
                forms.add(acronym)
    return {form for form in forms if len(form) > 1 and form not in STOP}

def content_keys(value):
    """Names and rejected alternatives stated directly in belief prose."""
    raw = str(value or "")
    forms = set()
    for match in re.finditer(
        r"\b([A-Z][A-Za-z0-9_+.-]*)\s+([A-Z][A-Za-z0-9_+.-]*)", raw
    ):
        left = match.group(1)
        pieces = re.findall(
            r"[A-Z]+(?=[A-Z][a-z]|\d|$)|[A-Z]?[a-z]+|[A-Z]+", left
        )
        acronym = "".join(piece[0] for piece in pieces).lower()
        forms.add(acronym + match.group(2)[0].lower())
    for match in CONTRAST_RE.finditer(raw):
        forms.update(terms(match.group(1)))
    return {form for form in forms if len(form) > 1 and form not in STOP}


def distance(left, right):
    """Damerau-Levenshtein distance, bounded to the only useful answers."""
    if left == right:
        return 0
    if abs(len(left) - len(right)) > 1:
        return 2
    if len(left) == len(right):
        differences = [i for i in range(len(left)) if left[i] != right[i]]
        if len(differences) == 1:
            return 1
        if (
            len(differences) == 2
            and differences[1] == differences[0] + 1
            and left[differences[0]] == right[differences[1]]
            and left[differences[1]] == right[differences[0]]
        ):
            return 1
        return 2
    shorter, longer = sorted((left, right), key=len)
    for i in range(len(longer)):
        if longer[:i] + longer[i + 1 :] == shorter:
            return 1
    return 2


def close(left, right):
    if min(len(left), len(right)) < 4:
        return False
    shorter, longer = sorted((left, right), key=len)
    if longer.startswith(shorter) and len(longer) - len(shorter) <= 3:
        return True
    if left[:2] != right[:2] and min(len(left), len(right)) < 6:
        return False
    return distance(left, right) <= 1


def overlaps(query, vocabulary):
    """Find guarded one-edit matches through a small deletion/swap index."""
    exact = set(query).intersection(vocabulary)
    owners = {}
    for token in vocabulary:
        forms = {token}
        if len(token) >= 4:
            forms.update(token[:i] + token[i + 1 :] for i in range(len(token)))
            forms.update(
                token[:i] + token[i + 1] + token[i] + token[i + 2 :]
                for i in range(len(token) - 1)
            )
        for form in forms:
            owners.setdefault(form, set()).add(token)
    ordered = sorted(vocabulary)
    near = set()
    for token in query:
        if token in exact or len(token) < 4:
            continue
        forms = {token}
        forms.update(token[:i] + token[i + 1 :] for i in range(len(token)))
        forms.update(
            token[:i] + token[i + 1] + token[i] + token[i + 2 :]
            for i in range(len(token) - 1)
        )
        candidates = set()
        for form in forms:
            candidates.update(owners.get(form, ()))
        for size in range(max(4, len(token) - 3), len(token)):
            prefix = token[:size]
            if prefix in vocabulary:
                candidates.add(prefix)
        start = bisect_left(ordered, token)
        for other in ordered[start:]:
            if not other.startswith(token):
                break
            if len(other) - len(token) <= 3:
                candidates.add(other)
        if any(close(token, other) for other in candidates):
            near.add(token)
    return exact, near


def attributes(event):
    return event.get("attributes") or {}


def eligible(event, request):
    if event.get("owner") != request.get("user"):
        return False
    attrs = attributes(event)
    if attrs.get("pinned") is True or attrs.get("superseded_by"):
        return False
    if attrs.get("resolved_at"):
        return False
    if "question" in str(attrs.get("type", "")).lower():
        return False
    status = str(attrs.get("epistemic_status", "")).lower()
    if "supersed" in status or "archiv" in status:
        return False
    scopes = attrs.get("scope")
    if scopes is None:
        return True
    if isinstance(scopes, str):
        scopes = [scopes]
    if "user:universal" in scopes:
        return False
    requested = request.get("scope") or []
    return bool(set(scopes).intersection(requested))


def capacity_allows(events, request):
    budget = request.get("budget") or {}
    if "maxBeliefs" not in budget:
        return True
    cap = budget.get("maxBeliefs")
    if not isinstance(cap, int) or cap <= 0:
        return False
    scopes = set(request.get("scope") or [])
    pinned = 0
    for event in events:
        attrs = attributes(event)
        event_scopes = attrs.get("scope") or []
        if isinstance(event_scopes, str):
            event_scopes = [event_scopes]
        if (
            event.get("owner") == request.get("user")
            and attrs.get("pinned") is True
            and "question" not in str(attrs.get("type", "")).lower()
            and not attrs.get("superseded_by")
            and not attrs.get("resolved_at")
            and "supersed" not in str(attrs.get("epistemic_status", "")).lower()
            and "archiv" not in str(attrs.get("epistemic_status", "")).lower()
            and scopes.intersection(event_scopes)
        ):
            pinned += 1
    return pinned < cap


def make_record(event, request):
    attrs = attributes(event)
    canonical = terms(attrs.get("canonical_name"))
    phrases = []
    keys = set(canonical)
    keys.update(content_keys(event.get("content")))
    for value in [attrs.get("canonical_name")] + list(attrs.get("aliases") or []):
        phrase = terms(value)
        if phrase:
            phrases.append(phrase)
            keys.update(name_forms(value, phrase))
            if len(phrase) == 1:
                keys.update(phrase)
    return {
        "event": event,
        "attrs": attrs,
        "ok": eligible(event, request),
        "keys": keys,
        "phrases": phrases,
        "content": set(terms(event.get("content"))),
        "base": 0.0,
        "score": 0.0,
    }


def score_record(record, query, document_frequency, count):
    attrs = record["attrs"]
    keys = record["keys"]
    targets = set(query).intersection(TARGETS)
    available = set(keys).union(record["content"])
    target_ok = not targets or targets.issubset(available)
    if not target_ok:
        record["base"] = 0.0
        return
    exact, near = overlaps(query, keys)
    score = 4.0 * len(exact) + 2.5 * len(near)
    query_set = set(query)
    query_phrase = " " + " ".join(query) + " "
    for phrase in record["phrases"]:
        if len(phrase) <= 1:
            continue
        covered = sum(
            token in query_set or any(close(token, item) for item in query)
            for token in phrase
        )
        if covered == len(phrase):
            score += 3.0
            if " " + " ".join(phrase) + " " in query_phrase:
                score += 1.0
        elif covered >= 2:
            score += 1.0

    content_exact, content_near = overlaps(query, record["content"])
    shared = content_exact.union(content_near)
    content_supported = len(shared) >= 2
    if not attrs and len(shared) == 1 and len(query) <= 4 and target_ok:
        content_supported = True
    if len(query) == 1 and shared and target_ok:
        token = next(iter(shared))
        content_supported = (
            len(token) >= 4
            and token not in GENERIC
            and document_frequency.get(token, count) <= 1
        )
    if len(shared) == 1 and len(query) <= 4 and target_ok:
        token = next(iter(shared))
        if (
            len(token) >= 6
            and token not in GENERIC
            and document_frequency.get(token, count) <= 1
        ) or (token == "live" and document_frequency.get(token, count) <= 1):
            content_supported = True
    if not content_supported and attrs.get("superseded_by") and shared and target_ok:
        token = max(sorted(shared), key=len)
        if len(token) >= 5 and token not in GENERIC:
            content_supported = True
    if content_supported:
        for token in sorted(content_exact):
            score += 1.0 + document_frequency.get(token, count) ** -0.5
        for token in sorted(content_near):
            score += 0.65
    record["base"] = score


def terminal(record, by_id):
    """Follow a supersession chain to its current, cycle-safe terminal."""
    seen = set()
    cursor = record
    while cursor["attrs"].get("superseded_by"):
        target_id = cursor["attrs"]["superseded_by"]
        target = by_id.get(target_id)
        if (
            target is None
            or target_id in seen
            or target["event"].get("owner") != record["event"].get("owner")
        ):
            break
        seen.add(target_id)
        cursor = target
    return cursor


def expand_graph(records):
    by_id = {record["event"]["id"]: record for record in records}

    # A historical mention can lead to the current belief, but never back to
    # obsolete beliefs. Decay keeps a direct match ahead of a routed one.
    for record in records:
        if record["base"] <= 0:
            continue
        cursor = record
        strength = 0.9
        seen = set()
        while cursor["attrs"].get("superseded_by"):
            target_id = cursor["attrs"]["superseded_by"]
            target = by_id.get(target_id)
            if target is None or target_id in seen:
                break
            if target["event"].get("owner") != record["event"].get("owner"):
                break
            seen.add(target_id)
            target["score"] = max(target["score"], record["base"] * strength)
            strength *= 0.9
            cursor = target

    # Relations and their participants explain one another. Two passes are
    # enough for a relation-to-entity-to-relation path in these small cases.
    for _ in range(2):
        changed = False
        for relation in records:
            if not relation["ok"] or relation["attrs"].get("type") != "relation":
                continue
            participants = relation["attrs"].get("participants") or []
            if relation["score"] > 0:
                for participant_id in participants:
                    original = by_id.get(participant_id)
                    if original is None:
                        continue
                    participant = terminal(original, by_id)
                    if not participant["ok"]:
                        continue
                    value = relation["score"] * 0.8
                    if value > participant["score"]:
                        participant["score"] = value
                        changed = True
            else:
                values = []
                for item in participants:
                    original = by_id.get(item)
                    if original is not None:
                        participant = terminal(original, by_id)
                        if participant["ok"]:
                            values.append(participant["score"])
                if values:
                    value = max(values) * 0.7
                    if value > relation["score"]:
                        relation["score"] = value
                        changed = True
        if not changed:
            break

    for record in records:
        record["score"] = max(record["score"], record["base"])
    return by_id


def solve(data):
    events = data.get("events") or []
    request = data.get("request") or {}
    query = terms(request.get("query"))
    budget = request.get("budget") or {}
    try:
        limit = max(0, min(10, int(budget.get("top_k", 10))))
    except (TypeError, ValueError):
        limit = 10
    if not query or not limit or not events or not capacity_allows(events, request):
        return []

    records = [make_record(event, request) for event in events]
    if not any(record["ok"] for record in records):
        return []
    document_frequency = {}
    for record in records:
        if not record["ok"]:
            continue
        for token in record["content"]:
            document_frequency[token] = document_frequency.get(token, 0) + 1
    for record in records:
        score_record(record, query, document_frequency, len(records))
    expand_graph(records)

    matched = any(record["ok"] and record["score"] > 0 for record in records)
    if not matched:
        return []
    candidates = [record for record in records if record["ok"]]
    candidates.sort(
        key=lambda record: (
            -record["score"],
            -int(record["event"].get("sequence") or 0),
            record["event"]["id"],
        )
    )
    return [record["event"]["id"] for record in candidates[:limit]]


def main():
    if len(sys.argv) > 1:
        input_path = sys.argv[1]
        output_path = (
            sys.argv[2]
            if len(sys.argv) > 2
            else "/output/" + os.path.basename(input_path).replace(".in", ".out")
        )
    else:
        name = next(name for name in os.listdir("/input") if name.endswith(".in"))
        input_path = "/input/" + name
        output_path = "/output/" + name[:-3] + ".out"
    with open(input_path, encoding="utf-8") as source:
        answer = solve(json.load(source))
    with open(output_path, "w", encoding="utf-8") as target:
        target.write(json.dumps(answer, separators=(",", ":")))


if __name__ == "__main__":
    main()
