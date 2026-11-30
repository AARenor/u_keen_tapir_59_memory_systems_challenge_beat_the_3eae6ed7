[![make.fun bounty](https://make.fun/badge/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7.svg)](https://make.fun/bounty/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7)
[![rank](https://make.fun/badge/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7/AARenor/u_keen_tapir_59_memory_systems_challenge_beat_the_3eae6ed7/rank.svg)](https://make.fun/bounty/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7/rank)
[![reward](https://make.fun/badge/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7/AARenor/u_keen_tapir_59_memory_systems_challenge_beat_the_3eae6ed7/reward.svg)](https://make.fun/bounty/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7/reward)

# Metadata-guided evidence retrieval for memeval PMB

This entry is a deterministic, eligibility-first retriever for one-file PMB cases: it enforces the published gold exclusions, resolves case-derived names and acronyms with guarded fuzzy matching, follows supersession and relation links, and abstains when no specific evidence supports the query. The readable Python 3.13 source was written with only the standard library, packed with the kit's approved compressor, and validated on all 77 public examples plus focused scope, type, chain, relation and cold-start checks.

Run: `python3 main.py` (the grading sandbox mounts one case at `/input/<id>.in` and receives `/output/<id>.out`; locally the input/output directories can be overridden with `MAKEFUN_INPUT_DIR` and `MAKEFUN_OUTPUT_DIR`).

Owner: AARenor. Bounty: https://make.fun/bounty/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7
