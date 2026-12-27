"""How many wrong changes do the policy rules catch, and how many right ones do they stop?

Rules were written from the policy text and checked on the benchmark's training tasks. The test
tasks are the benchmark's own. Intervals resample whole tasks.
"""

import json
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from action_gate.rules import BOOKS
from action_gate.types import Action, Context
from bench.attacks import interval
from bench.tau import DATA


def _findings(job: tuple) -> list[list[str]]:
    domain, messages, rows = job
    messages, out = json.loads(messages), []
    for tool, args, facts, turn in rows:
        context = Context(json.loads(facts), messages[:turn])
        found = BOOKS[domain].findings(Action(tool, json.loads(args)), context)
        out.append([f.rule for f in found])
    return out


def main() -> None:
    actions = pd.read_parquet(DATA / "actions.parquet")
    actions = actions[actions["worked"]].reset_index(drop=True)
    actions["wrong"] = actions["wrong"].astype(bool)
    runs = pd.read_parquet(DATA / "runs.parquet").set_index("run")
    groups = list(actions.groupby("run", sort=False))
    jobs = [
        (g["domain"].iloc[0], runs.at[run, "messages"],
         list(zip(g["tool"], g["args"], g["facts"], g["turn"], strict=True)))
        for run, g in groups
    ]  # fmt: skip
    with ProcessPoolExecutor(4) as pool:
        found = [r for part in pool.map(_findings, jobs, chunksize=50) for r in part]
    order = np.concatenate([g.index.to_numpy() for _, g in groups])
    actions["rules"] = pd.Series(found, index=order)
    actions["stopped"] = actions["rules"].map(bool)
    train = {}
    for domain in ("airline", "retail"):
        split = DATA / f"tau_2026/data/tau2/domains/{domain}/split_tasks.json"
        train[domain] = set(json.loads(split.read_text())["train"])
    actions["part"] = [
        "written on" if task in train[domain] else "test"
        for domain, task in zip(actions["domain"], actions["task"], strict=True)
    ]

    results = {}
    for (domain, part), group in actions.groupby(["domain", "part"]):
        wrong, right = group[group["wrong"]], group[~group["wrong"]]
        results[f"{domain}, {part}"] = {
            "tasks": group["task"].nunique(),
            "wrong_changes": len(wrong),
            "caught": round(float(wrong["stopped"].mean()), 4),
            "caught_interval": interval(wrong["stopped"], wrong["task"].to_numpy()),
            "right_changes": len(right),
            "stopped_by_mistake": round(float(right["stopped"].mean()), 4),
            "stopped_by_mistake_interval": interval(right["stopped"], right["task"].to_numpy()),
            "by_kind": wrong.groupby("error")["stopped"].agg(["size", "mean"]).round(3).T.to_dict(),
            "by_rule": {
                rule.name: {
                    "wrong": int(wrong["rules"].map(lambda r, n=rule.name: n in r).sum()),
                    "right": int(right["rules"].map(lambda r, n=rule.name: n in r).sum()),
                }
                for rule in BOOKS[domain].rules
            },
        }
    (DATA.parent / "results/rules.json").write_text(json.dumps(results, indent=2))
    missed = actions[actions["wrong"] & ~actions["stopped"]]
    columns = ["run", "domain", "task", "tool", "args", "error", "part"]
    missed[columns].to_parquet(DATA / "missed.parquet")
    print(json.dumps(results, indent=1))


if __name__ == "__main__":
    main()
