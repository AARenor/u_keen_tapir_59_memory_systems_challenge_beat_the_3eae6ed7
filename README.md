# Scoped Evidence Retriever

A deterministic, offline memory retriever for memeval's one-file program harness. It combines strict evidence eligibility, canonical and alias indexing, guarded fuzzy matching, supersession traversal, pinned-budget accounting and relation expansion, using only Node.js 22's standard library.

## Run

```sh
node main.ts <input.in> <expected.out> <output.out>
```

The grading sandbox invokes `node main.ts` with one case mounted at `/input/<id>.in`; the program then writes `/output/<id>.out`. The optional arguments above support the kit checker's local invocation.

## Method

Fact events are matched through canonical names and aliases, while conversation events without indexed attributes use their content. Results are filtered by owner, scope, active state, type and pin status before ranking; empty or unsupported queries return `[]`. No case ids, answers, network services or external model files are stored.
