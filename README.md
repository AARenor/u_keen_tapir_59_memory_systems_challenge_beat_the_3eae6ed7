[![make.fun bounty](https://make.fun/badge/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7.svg)](https://make.fun/bounty/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7)
[![rank](https://make.fun/badge/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7/AARenor/u_keen_tapir_59_memory_systems_challenge_beat_the_3eae6ed7/rank.svg)](https://make.fun/bounty/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7)
[![reward](https://make.fun/badge/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7/AARenor/u_keen_tapir_59_memory_systems_challenge_beat_the_3eae6ed7/reward.svg)](https://make.fun/bounty/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7)

# PMB evidence retrieval

This entry is a self-contained Python retriever for memeval's one-file-in, one-file-out PMB format: it filters events by the published evidence-eligibility rule, then ranks eligible beliefs with idf-weighted alias and fuzzy matching plus supersession and relation expansion. It was written from the competition rules and the 77 public examples, and passes all 77 local checker cases in about 32 ms per case on average.

Run it here with: `python3 main.py` (the harness mounts one case at `/input/<id>.in` and reads `/output/<id>.out`).

[View the bounty on make.fun](https://make.fun/bounty/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7).
