[![make.fun bounty](https://make.fun/badge/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7.svg)](https://make.fun/bounty/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7)
[![rank](https://make.fun/badge/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7/AARenor/u_keen_tapir_59_memory_systems_challenge_beat_the_3eae6ed7/rank.svg)](https://make.fun/bounty/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7/rank)
[![reward](https://make.fun/badge/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7/AARenor/u_keen_tapir_59_memory_systems_challenge_beat_the_3eae6ed7/reward.svg)](https://make.fun/bounty/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7/reward)

# Metadata-guided evidence retrieval for memeval PMB

This entry is a deterministic, eligibility-first retriever for the one-file PMB cases: it filters out beliefs that cannot be gold, then ranks the survivors with spelling-tolerant matching against each case's own canonical names, aliases and text, following supersession chains and relation links while abstaining when no specific evidence supports the query. It was written in Python 3.13 with only the standard library, then checked against the kit's 77 public examples and additional synthetic cases covering the documented hidden-case categories.

Run: `python3 main.py` (the grading sandbox mounts one case at `/input/<id>.in` and receives `/output/<id>.out`; locally the input/output directories can be overridden with `MAKEFUN_INPUT_DIR` and `MAKEFUN_OUTPUT_DIR`).

Owner: AARenor. Bounty: https://make.fun/bounty/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7
