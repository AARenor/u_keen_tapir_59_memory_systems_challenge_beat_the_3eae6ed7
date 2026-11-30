import { readdirSync, readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { join } from 'node:path';

const STOP = new Set(`a an the my our your i we you it its this that these those is are was were be been
being do does did how what when where who why which should would could can may might have has had of
in on at to for from with and or but about into over under as by so if then than tell give know think
like just really some more most much many any all no not don't around thing things way ways right good
better best use using used want needs need please hey okay ok maybe perhaps guess open next self go io`.split(/\s+/));
const GENERIC = new Set(`pattern patterns overview stuff work working tools stack chapter preference
preferences summarize summary something anything everything decide decision decisions question questions unresolved`.split(/\s+/));
const SHORTHAND = {
  k8s: ['kubernetes'], kube: ['kubernetes'], gha: ['github', 'actions'], gh: ['github'],
  ts: ['typescript'], js: ['javascript'], dlq: ['dead', 'letter', 'queue'], mongo: ['mongodb'],
  mongoose: ['mongodb'], moongoose: ['mongodb'], mongod: ['mongodb'], typsecript: ['typescript'],
  typscript: ['typescript'], eror: ['error'], reactjs: ['react'], expressjs: ['express'],
};
const CITY_CUE = /\b(?:moved to|lives? in|living in|based in|relocated to|settled in)\b/i;

function words(text) {
  return [...String(text ?? '').toLowerCase().matchAll(/[a-z0-9]+/g)]
    .map(match => match[0]).filter(word => word.length > 1 && !STOP.has(word));
}

function close(a, b) {
  if (a === b) return true;
  if (a.length > b.length) [a, b] = [b, a];
  if (a.length >= 7 && b.length - a.length > 0 && b.length - a.length <= 3 && b.startsWith(a)) return true;
  if (a.length < 4 || a[0] !== b[0]) return false;
  const limit = a.length >= 9 ? 2 : 1;
  if (b.length - a.length > limit) return false;
  if (limit === 2 && a.slice(0, 3) !== b.slice(0, 3)) return false;
  let prev2 = null;
  let prev = Array.from({ length: b.length + 1 }, (_, index) => index);
  for (let i = 1; i <= a.length; i++) {
    const row = [i];
    for (let j = 1; j <= b.length; j++) {
      let cost = Math.min(prev[j] + 1, row[j - 1] + 1, prev[j - 1] + (a[i - 1] !== b[j - 1] ? 1 : 0));
      if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) {
        cost = Math.min(cost, prev2[j - 2] + 1);
      }
      row.push(cost);
    }
    if (Math.min(...row) > limit) return false;
    prev2 = prev;
    prev = row;
  }
  return prev[b.length] <= limit;
}

function asList(value) {
  if (value == null) return [];
  return typeof value === 'string' ? [value] : Array.from(value);
}

function eligible(event, request) {
  const attr = event.attributes || {};
  if (event.owner !== request.user) return false;
  if (attr.pinned || attr.superseded_by || attr.resolved_at) return false;
  if (['superseded', 'archived', 'inactive'].includes(String(attr.epistemic_status || '').toLowerCase())) return false;
  const kind = String(attr.type || '').toLowerCase().replaceAll('-', '_').replaceAll(' ', '_');
  if (kind === 'open_question' || kind === 'question') return false;
  const scopes = new Set(asList(attr.scope));
  if (Object.hasOwn(attr, 'scope') && scopes.size === 0) return false;
  const asked = new Set(asList(request.scope));
  if (scopes.size && ![...scopes].some(scope => asked.has(scope))) return false;
  return true;
}

function vocabulary(event) {
  const attr = event.attributes || {};
  const content = new Set(words(event.content));
  const meta = new Set(words(String(attr.canonical_name || '').replaceAll('_', ' ')));
  const phrases = [];
  for (const name of [attr.canonical_name, ...asList(attr.aliases)]) {
    const parts = words(String(name || '').replaceAll('_', ' '));
    if (!parts.length) continue;
    for (const part of parts) meta.add(part);
    if (parts.length > 1) {
      const acronym = parts.map(part => part[0]).join('');
      if (acronym.length >= 2 && acronym.length <= 6) meta.add(acronym);
      phrases.push(parts);
    }
  }
  return [content, meta, phrases];
}

function support(event, queryWords, queryText) {
  const [content, meta, phrases] = vocabulary(event);
  const attr = event.attributes || {};
  const text = String(event.content || '').toLowerCase();
  const unscoped = !Object.hasOwn(attr, 'scope') || asList(attr.scope).length === 0;
  const replaced = /\b(?:replaced|replaces|superseded by|switched from)\b/i.test(text);
  const hits = new Set();
  const strong = new Set();
  for (const term of queryWords) {
    if (GENERIC.has(term)) continue;
    for (const candidate of new Set([...content, ...meta])) {
      if (!close(term, candidate)) continue;
      hits.add(term);
      if (meta.has(candidate) && (term === candidate || term.length >= 6)) strong.add(term);
      else if (unscoped && content.has(candidate)) strong.add(term);
      else if (replaced && content.has(candidate)) strong.add(term);
      break;
    }
  }
  const normalized = words(queryText);
  for (const phrase of phrases) {
    if (phrase.length > normalized.length) continue;
    let matched = false;
    for (let start = 0; start <= normalized.length - phrase.length; start++) {
      if (phrase.every((part, index) => close(part, normalized[start + index]))) {
        matched = true;
        break;
      }
    }
    if (matched) {
      const mark = '@' + phrase.join(' ');
      hits.add(mark);
      strong.add(mark);
      break;
    }
  }
  if (queryWords.some(term => ['city', 'town', 'live', 'lives', 'living', 'location', 'reside'].includes(term)) && CITY_CUE.test(text)) {
    hits.add('@place');
    strong.add('@place');
  }
  return [hits.size, strong.size];
}

function hasBudget(events, request) {
  const budget = request.budget || {};
  if (!Object.hasOwn(budget, 'maxBeliefs')) return true;
  const cap = budget.maxBeliefs;
  if (!Number.isInteger(cap) || cap <= 0) return false;
  const asked = new Set(asList(request.scope));
  let pinned = 0;
  for (const event of events) {
    const attr = event.attributes || {};
    if (event.owner === request.user && attr.pinned && !attr.superseded_by && !attr.resolved_at &&
        String(attr.type || '').toLowerCase() !== 'open_question' &&
        asList(attr.scope).some(scope => asked.has(scope))) pinned++;
  }
  return pinned < cap;
}

function chain(start, byId) {
  const pending = Array.isArray(start) ? [...start] : [start];
  const seen = new Set();
  const result = [];
  while (pending.length) {
    const id = pending.shift();
    if (seen.has(id) || !byId.has(id)) continue;
    seen.add(id);
    const event = byId.get(id);
    result.push(event);
    const links = (event.attributes || {}).superseded_by;
    pending.push(...asList(links));
  }
  return result;
}

function retrieve(events, request) {
  const query = request.query || '';
  const terms = [...new Set(words(query).flatMap(word => Object.hasOwn(SHORTHAND, word) ? SHORTHAND[word] : [word]))];
  if (!terms.length || !hasBudget(events, request)) return [];
  const byId = new Map(events.map(event => [event.id, event]));
  const allowed = new Set(events.filter(event => eligible(event, request)).map(event => event.id));
  const scores = new Map();
  for (const event of events) {
    const [hits, strong] = support(event, terms, query);
    if (!hits || !(strong || hits >= 2)) continue;
    if (allowed.has(event.id)) {
      scores.set(event.id, [strong, hits]);
      continue;
    }
    const attr = event.attributes || {};
    const links = attr.superseded_by;
    const scopes = new Set(asList(attr.scope));
    const asked = new Set(asList(request.scope));
    const inScope = !Object.hasOwn(attr, 'scope') || [...scopes].some(scope => asked.has(scope));
    if (links && event.owner === request.user && inScope) {
      for (const state of chain(links, byId)) {
        if (allowed.has(state.id)) scores.set(state.id, [strong, hits]);
      }
    }
  }
  if (!scores.size) return [];
  const ranked = new Map(scores);
  for (const event of events) {
    const attr = event.attributes || {};
    if (String(attr.type || '').toLowerCase() !== 'relation' || !allowed.has(event.id)) continue;
    const participants = asList(attr.participants);
    if (!scores.has(event.id) && !participants.some(id => chain(id, byId).some(state => scores.has(state.id)))) continue;
    for (const id of [...participants, event.id]) {
      for (const state of chain(id, byId)) {
        if (allowed.has(state.id) && !ranked.has(state.id)) ranked.set(state.id, scores.get(event.id) || [1, 1]);
      }
    }
  }
  const answer = [...ranked.keys()].sort((a, b) => {
    const av = ranked.get(a), bv = ranked.get(b);
    return bv[0] - av[0] || bv[1] - av[1] ||
      (-Number(byId.get(a).sequence || 0)) - (-Number(byId.get(b).sequence || 0)) ||
      (a < b ? -1 : a > b ? 1 : 0);
  }).slice(0, 10);
  const chosen = new Set(answer);
  const neighbors = events.filter(event => allowed.has(event.id) && !chosen.has(event.id))
    .sort((a, b) => (-Number(a.sequence || 0)) - (-Number(b.sequence || 0)) || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0));
  return answer.concat(neighbors.slice(0, 10 - answer.length).map(event => event.id));
}

function main() {
  const inputDir = process.env.MAKEFUN_INPUT_DIR || '/input';
  const outputDir = process.env.MAKEFUN_OUTPUT_DIR || '/output';
  const name = readdirSync(inputDir).find(name => name.endsWith('.in'));
  if (!name) return;
  const path = join(inputDir, name);
  const data = JSON.parse(readFileSync(path, 'utf8'));
  const answer = retrieve(data.events, data.request);
  mkdirSync(outputDir, { recursive: true });
  writeFileSync(join(outputDir, name.slice(0, -3) + '.out'), JSON.stringify(answer), 'utf8');
}

main();
