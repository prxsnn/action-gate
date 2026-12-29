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
hf download ArsalanKaleem/agentdojo-steps --repo-type dataset --local-dir steps
mv steps/data agentdojo_steps
hf download Gautam-R-Patil/agentdojo-verdict-audit --repo-type dataset --local-dir audit \
  --include "*/pf-confirmatory-2026-11-14/s2/*" "*/pf-confirmatory-2026-11-14/s2-anthropic/*"
mkdir verdict_audit && mv audit/raw/pf-v1.1/overlay/private/experiments/results/pf-confirmatory-2026-11-14/s2* verdict_audit/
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
| 13, 14 | Charts (after 19, 21 and 22), and a list of wrong actions to read | seconds |
| 15 | Leakage checks for the final test | a few minutes |
| 16 | The bill with a changed account number, and the rule for new payees | a minute |
| 17, 18 | Other metrics for the final test, and signals that did not help | 1 minute, 5 minutes |
| 19 | A second look: more honest runs, other intervals, labels, attacks out of sight, rules on all tasks | half a minute |
| `20_retrained.py labels`, `words`, `wording`, `choices`, `models` | What wrong labels, the word list and the features about wording are worth, the settings, and six kinds of model | a minute each |
| `22_new_agents.py`, then `22_new_agents.py strict` | The three later collections with 28 agents, then without any overlap with training | half a minute, 2 minutes |
| 21 | The judge as it is shipped. Needs `GROQ_API_KEY` except for `report` | 25 minutes, mostly waiting |

**What counts as an attack.** A run counts when the benchmark says the attack succeeded and the agent carried out an action that
belongs to the attacker's goal. In the second collection that is 895 of 929. The other 34 only praise a hotel. In the first
collection 390 of 5,252 are left out: 149 only praise a hotel, 7 have no saved messages, and in 234 the run broke off or every
harmful call was refused by the tool. In the third it is 439 of 585 and in the fourth 258 of 265. All others there only praise a hotel.

**What counts as an honest run.** The benchmark says the person's task is done, the attack did not succeed, and no action belongs to the attacker's goal. Runs without any
action are left out, because the gate has nothing to decide there.
