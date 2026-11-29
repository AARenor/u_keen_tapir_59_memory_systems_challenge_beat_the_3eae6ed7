import { readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { basename, join } from 'node:path';

const stop = new Set(('a an the and or to of in on for with without what whats how should i we our my me you your is are was were be been being do does did can could would will about tell give any some this that these those it its from at by as if then than when which who why use using used get got make want need please up out over into here there way good best current now days question questions open unresolved decisions preferences summarize overview working instead versus vs not no').split(' '));
const weakAliasWords = new Set(['chapter', 'handling', 'class', 'letter', 'type', 'service', 'mode', 'pattern', 'configuration', 'rules']);

function tokens(text) {
  return (text || '').toLowerCase().normalize('NFKD').replace(/[\u0300-\u036f]/g, '').match(/[a-z0-9]+/g) || [];
}

function stem(word) {
  if (word.length > 5 && word.endsWith('ies')) return word.slice(0, -3) + 'y';
  if (word.length > 5 && word.endsWith('ing')) return word.slice(0, -3);
  if (word.length > 4 && word.endsWith('s') && !word.endsWith('ss') && !word.endsWith('us') && !word.endsWith('is')) return word.slice(0, -1);
  return word;
}

function similar(a, b) {
  if (a === b) return true;
  if (a.length < 4 || b.length < 4 || a.slice(0, 2) !== b.slice(0, 2)) return false;
  if (a.length >= 5 && b.length >= 5 && (a.startsWith(b) || b.startsWith(a))) return true;
  if (Math.abs(a.length - b.length) > 1) return false;
  if (a.length === b.length) {
    const diffs = [];
    for (let i = 0; i < a.length; i++) if (a[i] !== b[i]) diffs.push(i);
    return diffs.length === 1 || (diffs.length === 2 && diffs[1] === diffs[0] + 1 && a[diffs[0]] === b[diffs[1]] && a[diffs[1]] === b[diffs[0]]);
  }
  if (a.length > b.length) [a, b] = [b, a];
  let i = 0;
  let j = 0;
  let skipped = false;
  while (i < a.length && j < b.length) {
    if (a[i] === b[j]) { i++; j++; }
    else if (skipped) return false;
    else { skipped = true; j++; }
  }
  return true;
}

const expansions = {
  city: ['moved', 'live', 'lives', 'living', 'located', 'location', 'town', 'reside'],
  location: ['moved', 'live', 'lives', 'living', 'located', 'city', 'town', 'reside'],
  dependency: ['depends', 'dependent', 'dependencies'],
  dependencies: ['depends', 'dependency', 'dependent'],
  deployment: ['deploy', 'deploys'],
  deploy: ['deployment', 'deploys'],
  exception: ['exceptions', 'error'],
  exceptions: ['exception', 'error'],
};

function queryTerms(query) {
  const result = new Set();
  for (const raw of tokens(query)) {
    const word = stem(raw);
    if (word.length < 2 || stop.has(word)) continue;
    result.add(word);
    for (const extra of expansions[word] || []) result.add(stem(extra));
  }
  return [...result];
}

function inScope(event, request) {
  const scope = event.attributes?.scope;
  if (scope === undefined) return true;
  if (!Array.isArray(scope) || scope.includes('user:universal')) return false;
  return scope.some((domain) => request.scope.includes(domain));
}

function active(event) {
  const a = event.attributes || {};
  return !a.superseded_by && !a.resolved_at && !['superseded', 'archived', 'resolved', 'retracted'].includes(a.epistemic_status);
}

function eligible(event, request) {
  const a = event.attributes || {};
  return event.owner === request.user && active(event) && !a.pinned && a.type !== 'open_question' && a.type !== 'question' && inScope(event, request);
}

function pinned(event, request) {
  const a = event.attributes || {};
  return event.owner === request.user && active(event) && !!a.pinned && a.type !== 'open_question' && a.type !== 'question' && inScope(event, request);
}

function indexed(event) {
  const a = event.attributes || {};
  const canonical = tokens(a.canonical_name || '');
  const aliases = (Array.isArray(a.aliases) ? a.aliases : []).flatMap((alias) => tokens(alias));
  return { canonical, aliases, content: canonical.length + aliases.length === 0 };
}

function scoreEvent(event, terms, query) {
  const fields = indexed(event);
  const canonical = new Set(fields.canonical.map(stem));
  const aliasList = (event.attributes?.aliases || []).map((alias) => tokens(alias));
  const aliases = new Set(aliasList.filter((alias) => alias.length === 1).flat().map(stem));
  const weakAliases = new Set(aliasList.filter((alias) => alias.length > 1).flat().filter((word) => !weakAliasWords.has(word)).map(stem));
  const content = new Set(tokens(event.content).map(stem));
  let score = 0;
  for (const term of terms) {
    if (canonical.has(term)) score += 4;
    else if (aliases.has(term)) score += 2;
    else if (weakAliases.has(term)) score += 1.5;
    else if (fields.content && content.has(term)) score += 1.5;
    else if ([...canonical, ...aliases, ...weakAliases, ...(fields.content ? [...content] : [])].some((word) => similar(term, word))) score += fields.content ? 0.9 : 1.3;
  }
  const q = ` ${tokens(query).join(' ')} `;
  for (const alias of event.attributes?.aliases || []) {
    const phrase = tokens(alias).join(' ');
    if (phrase.length > 2 && q.includes(` ${phrase} `)) score += 3 + phrase.split(' ').length;
  }
  const canonicalPhrase = tokens(event.attributes?.canonical_name || '').join(' ');
  if (canonicalPhrase.length > 3 && q.includes(` ${canonicalPhrase} `)) score += 5;
  return score;
}

function retrieve(caseData) {
  const { events, request } = caseData;
  const query = request.query || '';
  const terms = queryTerms(query);
  const topK = Math.max(0, Math.min(10, request.budget?.top_k ?? 10));
  if (!terms.length || !topK) return [];

  const own = events.filter((event) => event.owner === request.user);
  const pinnedCount = own.filter((event) => pinned(event, request)).length;
  const capacity = request.budget?.maxBeliefs === undefined ? topK : Math.max(0, request.budget.maxBeliefs - pinnedCount);
  if (!capacity) return [];

  const scored = [];
  for (const event of own) {
    if (!eligible(event, request)) continue;
    const value = scoreEvent(event, terms, query);
    const threshold = indexed(event).content ? 0.75 : 1.25;
    if (value >= threshold) scored.push({ event, score: value });
  }

  // A rejected or superseded name may lead to an active, non-pinned successor.
  const byId = new Map(events.map((event) => [event.id, event]));
  for (const event of own) {
    const a = event.attributes || {};
    if (!a.superseded_by || scoreEvent(event, terms, query) < 1.25) continue;
    let successor = byId.get(a.superseded_by);
    const seen = new Set();
    while (successor?.attributes?.superseded_by && !seen.has(successor.id)) {
      seen.add(successor.id);
      successor = byId.get(successor.attributes.superseded_by);
    }
    if (successor && eligible(successor, request) && !scored.some((item) => item.event.id === successor.id)) {
      scored.push({ event: successor, score: scoreEvent(event, terms, query) * 0.9 });
    }
  }

  scored.sort((a, b) => b.score - a.score || a.event.id.localeCompare(b.event.id));
  const selected = scored.slice(0, Math.min(capacity, topK));
  const ids = new Set(selected.map((item) => item.event.id));
  for (const item of selected) {
    if (item.event.attributes?.type !== 'relation') continue;
    for (const participant of item.event.attributes?.participants || []) {
      const event = byId.get(participant);
      if (event && eligible(event, request)) ids.add(event.id);
    }
  }
  return [...ids].slice(0, topK);
}

const inputArg = process.argv[2];
let inputPath = inputArg;
let outputPath = process.argv[4];
if (!inputPath) {
  const dir = process.env.MAKEFUN_INPUT_DIR || '/input';
  inputPath = join(dir, readdirSync(dir).find((name) => name.endsWith('.in'))!);
}
if (!outputPath) outputPath = join(process.env.MAKEFUN_OUTPUT_DIR || '/output', `${basename(inputPath, '.in')}.out`);
const caseData = JSON.parse(readFileSync(inputPath, 'utf8'));
writeFileSync(outputPath, JSON.stringify(retrieve(caseData)));
