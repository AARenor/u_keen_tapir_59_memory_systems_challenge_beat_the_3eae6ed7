[![make.fun bounty](https://make.fun/badge/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7.svg)](https://make.fun/bounty/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7)
[![rank](https://make.fun/badge/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7/AARenor/u_keen_tapir_59_memory_systems_challenge_beat_the_3eae6ed7/rank.svg)](https://make.fun/bounty/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7)
[![reward](https://make.fun/badge/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7/AARenor/u_keen_tapir_59_memory_systems_challenge_beat_the_3eae6ed7/reward.svg)](https://make.fun/bounty/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7)

# Evidence sieve for memeval PMB retrieval

This entry is a deterministic, eligibility-first evidence sieve for memeval's one-file PMB cases. It filters events by owner, scope and belief status, then scores aliases, abbreviations, near-miss spellings and named relations to choose at most ten citations or return an empty result. It was written from scratch in Python 3.13 with only the standard library and calibrated against the kit's public examples.

Run in the grading sandbox with `python3 main.py`; the program reads the single `/input/<id>.in` case and writes `/output/<id>.out`. The dev pack grades 77/77 public cases under the kit's checker in about 0.06 s per case.

Owner: AARenor. Bounty: https://make.fun/bounty/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7
