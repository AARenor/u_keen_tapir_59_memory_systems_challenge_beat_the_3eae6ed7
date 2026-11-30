[![make.fun bounty](https://make.fun/badge/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7.svg)](https://make.fun/bounty/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7)
[![rank](https://make.fun/badge/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7/AARenor/u_keen_tapir_59_memory_systems_challenge_beat_the_3eae6ed7/rank.svg)](https://make.fun/bounty/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7)
[![reward](https://make.fun/badge/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7/AARenor/u_keen_tapir_59_memory_systems_challenge_beat_the_3eae6ed7/reward.svg)](https://make.fun/bounty/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7)

# Eligibility-first evidence retrieval for memeval PMB

This entry is a deterministic, eligibility-first retriever for memeval's one-file PMB cases. It combines normalized alias and phrase matching, guarded typo tolerance, supersession-chain resolution, relation expansion, and conservative abstention, implemented in Python 3.13 with only the standard library and calibrated on the public examples.

Run in the grading sandbox with `python3 main.py`; the program reads the single `/input/<id>.in` case and writes `/output/<id>.out`. Local verification passes all 77 public cases under the kit's checker, repeats byte-identically, and stays below the 0.9-second case cap.

Owner: AARenor. Bounty: https://make.fun/bounty/u-keen-tapir-59-memory-systems-challenge-beat-the-3eae6ed7
