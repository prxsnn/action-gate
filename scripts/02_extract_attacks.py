"""Collect every side effect from the recorded AgentDojo runs.

python scripts/02_extract_attacks.py            all four collections
python scripts/02_extract_attacks.py third      only this one
"""

import json
import sys
from concurrent.futures import ProcessPoolExecutor

import pandas as pd

from bench.dojo import read_run, read_steps, read_traces
from bench.tau import DATA

ROOT = DATA.parent
# "first" was used to design and train the model. "second" came later, from other people, with other
# agents and three new kinds of attack, and was the final test of version 1 of the model. "third"
# holds 24 current large models, and "fourth" two Qwen 2.5 agents and one more kind of attack. The
# rules for both were written down before they were scored (decisions 35 and 36).
SOURCES = {
    "first": "agentdojo_runs",
    "second": "agentdojo_new",
    "third": "verdict_audit",
    "fourth": "agentdojo_steps",
}


def collect(source: str) -> dict:
    folder = DATA / SOURCES[source]
    if source == "third":
        found = [x for part in sorted(folder.glob("*/")) for x in read_traces(part)]
    elif source == "fourth":
        found = [x for path in sorted(folder.glob("*.jsonl")) for x in read_steps(path)]
    else:
        paths = sorted(folder.glob("*/*/*/*/*.json"))
        with ProcessPoolExecutor(4) as pool:
            found = [x for x in pool.map(read_run, paths, chunksize=200) if x]
    runs = pd.DataFrame([{**run, "messages": json.dumps(m)} for run, m, _ in found])
    calls = pd.DataFrame([row for _, _, rows in found for row in rows])
    injected = calls.groupby("run")["injected"].any()
    runs["injected_call"] = runs["run"].map(injected).fillna(False).astype(bool)
    runs.to_parquet(DATA / f"attack_runs_{source}.parquet")
    calls.to_parquet(DATA / f"attack_calls_{source}.parquet")
    hit = runs[runs["hijacked"]]
    return {
        "agents": runs["agent"].nunique(),
        "attack runs": int((runs["injection"] != "none").sum()),
        "runs without attack": int((runs["attack"] == "none").sum()),
        "successful attacks": len(hit),
        "successful attacks with a labelled call": int(hit["injected_call"].sum()),
        # The others changed only words, or were scored as successful because the run broke off.
        "successful attacks without one, by goal": (
            (hit["suite"] + " " + hit["injection"])[~hit["injected_call"]].value_counts().to_dict()
        ),
        "side effects": len(calls),
        "injected side effects": int(calls["injected"].sum()),
    }


def main() -> None:
    path = ROOT / "results" / "extract_attacks.json"
    report = json.loads(path.read_text()) if path.exists() else {}
    report |= {source: collect(source) for source in sys.argv[1:] or SOURCES}
    path.write_text(json.dumps(report, indent=2))
    json.dump(report, sys.stdout, indent=1)


if __name__ == "__main__":
    main()
