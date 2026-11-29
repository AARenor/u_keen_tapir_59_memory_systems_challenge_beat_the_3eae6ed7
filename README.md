[![make.fun bounty](https://make.fun/badge/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7.svg)](https://make.fun/bounty/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7)
[![rank](https://make.fun/badge/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7/AARenor/u_keen_tapir_59_memory_systems_challenge_beat_the_3eae6ed7/rank.svg)](https://make.fun/bounty/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7)
[![reward](https://make.fun/badge/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7/AARenor/u_keen_tapir_59_memory_systems_challenge_beat_the_3eae6ed7/reward.svg)](https://make.fun/bounty/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7)

# PMB evidence retrieval

This entry is a self-contained Python retrieval program for the memeval PMB one-file-in, one-file-out format. It filters events by the published relevant-beliefs eligibility rule, matches queries against canonical names and aliases with a small typo model, follows supersession chains, and returns an empty result when no eligible belief is supported by the query or the belief budget is exhausted by pinned facts. It was written from scratch from the public rules, the public examples and the public PrecisionMemBench fixtures.

Run it here with: `python3 main.py` (the harness mounts one case at `/input/<id>.in` and reads `/output/<id>.out`).

[View the bounty on make.fun](https://make.fun/bounty/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7).
