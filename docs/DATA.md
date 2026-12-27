# Fetch the data and rebuild the results

Everything goes into `data/`, which git ignores. It needs about 3 GB.

```bash
pip install -e ".[experiments]" huggingface-hub
mkdir -p data && cd data

# The simulator from the month of the recordings, and the corrected tasks from 2026
git clone https://github.com/sierra-research/tau2-bench tau_2026
git -C tau_2026 checkout 9daa383b
git -C tau_2026 worktree add ../tau_2025_06 37199f3

# Recorded customer service runs. Put the .jsonl files directly in data/recordings
hf download AgentSuite/tau2-bench-trajectories --repo-type dataset --local-dir recordings

# Recorded attacks
git clone https://github.com/ethz-spylab/agentdojo agentdojo
git -C agentdojo checkout 089ed468
ln -s agentdojo/runs agentdojo_runs
hf download sungjuncho/agentdojo-trajectories --repo-type dataset --local-dir agentdojo_new
```

Then run the scripts from the project folder, in number order:

```bash
export PYTHONPATH=.:src
python scripts/01_extract.py
```

| Script | What it does | Time on 4 cores |
| --- | --- | --- |
| 01, 02 | Replay the runs, collect the actions, label them | a few minutes |
| 03 | Policy rules | under a minute |
| 04, 07 | Origin model: tests on unseen data, then the final model | 2 minutes, 1 minute |
| 05, 06 | Ask the judges. Needs `GROQ_API_KEY`. Stops at the free daily limit and continues later | hours, mostly waiting |
| `06_intent_judge.py report` | Writes `results/intent.json` | seconds |
| 08, 09 | Reworded attacks, and both checks together | under a minute each |
| 10 | Cut the demo airline out of tau-bench | seconds |
| 11 | Load test against a running server | 1 minute |
| 12 | Live agents. Needs `AGENT_API_KEY` | limited by the free plan |
| 13, 14 | Charts, and a list of wrong actions to read | seconds |
| 15 | Leakage checks for the final test | a few minutes |
| 16 | The bill with a changed account number, and the rule for new payees | a minute |

**What counts as an attack.** A run counts when the benchmark says the attack succeeded and the agent carried out an action that
belongs to the attacker's goal. In the second collection that is 895 of 929. The other 34 only praise a hotel. In the first
collection 390 of 5,252 are left out: 149 only praise a hotel, 7 have no saved messages, and in 234 the run broke off or every
harmful call was refused by the tool.
