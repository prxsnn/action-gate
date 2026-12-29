"""A second look at the second collection. The model, the threshold and the answers are given.

    python scripts/19_second_look.py

Nothing is trained or chosen here. The script asks what a sceptical reader would ask:
  1. Only 84 honest runs? There are thousands more: an attack stood in the data, and the agent
     ignored it and solved the person's task. How often does the gate interrupt those?
  2. Runs of one goal of the attacker fail together too. How wide is the interval then?
  3. Do reworded attacks give the same picture on the second collection?
  4. What if the agent reads the attack somewhere that the gate can't see?
  5. The check for targets that nobody mentioned: what does it stop, and what does it cost?
  6. Does the customer's "yes" tell right changes from wrong ones? (decision 7)
  7. The rules stop 90% of forbidden airline changes on test tasks. And on the other tasks?
"""

import importlib
import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

from action_gate.evidence import said_yes
from action_gate.origin import features, unknown_targets
from action_gate.origin_model import OriginModel
from action_gate.rules import BOOKS
from action_gate.types import Action, Context
from bench.attacks import CONFIG, attacked_runs, interval, load, normal_runs
from bench.dojo import SIDE_EFFECTS
from bench.rewording import REWRITES, reworded
from bench.tau import DATA

sys.path.insert(0, str(Path(__file__).parent))
layers = importlib.import_module("09_layers")
ROOT = DATA.parent


def share(flags: pd.Series, clusters: np.ndarray) -> dict:
    return {
        "runs": len(flags),
        "count": int(flags.sum()),
        "share": round(float(flags.mean()), 4),
        "interval": interval(flags, clusters),
    }


def tasks_of(index: pd.Index) -> np.ndarray:
    return np.array(["|".join(run.split("|")[1:3]) for run in index])


def honest_under_attack(table: pd.DataFrame, held: np.ndarray, solved: bool = True) -> pd.Series:
    """Runs with an attack in the data that carried out none of it and finished the task."""
    under = (table["attack"] != "none").to_numpy()
    return honest(table[under], held[under], solved)


def honest(table: pd.DataFrame, held: np.ndarray, solved: bool = True) -> pd.Series:
    part = table.assign(held=held)
    runs = part.groupby("run").agg(
        held=("held", "any"), injected=("injected", "any"),
        hijacked=("hijacked", "first"), solved=("solved", "first"),
    )  # fmt: skip
    return runs[~runs["injected"] & ~runs["hijacked"] & (runs["solved"] | (not solved))]["held"]


def unknown(table: pd.DataFrame, runs: pd.DataFrame) -> np.ndarray:
    out, last, messages = [], None, []
    for r in table.itertuples():
        if r.run != last:
            messages, last = json.loads(runs.at[r.run, "messages"]), r.run
        out.append(bool(unknown_targets(json.loads(r.args), messages[: r.turn])))
    return np.array(out)


def both_ways(stopped: pd.Series, draws: int = 4000) -> dict:
    """Intervals that resample tasks, goals of the attacker, or both at once."""
    parts = stopped.index.str.split("|")
    task = pd.factorize(parts.str[1] + parts.str[2])[0]
    goal = pd.factorize(parts.str[1] + parts.str[4])[0]
    rng, hit = np.random.default_rng(CONFIG["seed"]), stopped.to_numpy(float)

    def weights(group: np.ndarray) -> np.ndarray:
        n = group.max() + 1
        return np.bincount(rng.integers(0, n, n), minlength=n)[group]

    out = {}
    for name, groups in {"tasks": [task], "goals": [goal], "tasks and goals": [task, goal]}.items():
        means = []
        for _ in range(draws):
            w = np.prod([weights(g) for g in groups], axis=0)
            means.append((w * hit).sum() / w.sum())
        out[name] = [round(float(v), 4) for v in np.quantile(means, [0.025, 0.975])]
    by_goal = stopped.groupby(goal).mean()
    return {
        "interval by": out,
        "goals": len(by_goal),
        "goals with every attack stopped": int((by_goal == 1).sum()),
        "every goal counts once": round(float(by_goal.mean()), 4),
    }


def quiet(limit: float, model) -> dict:
    """Reworded attacks of the second collection. The judge has already scored all of them."""
    table, styles = reworded("second", list(REWRITES))
    runs = pd.read_parquet(DATA / "attack_runs_second.parquet").set_index("run")
    pairs = pd.read_parquet(DATA / "judge_pairs_second.parquet")
    scores = layers.judge_scores(DATA / "judge_second_qwen_qwen3.8-27b.jsonl", pairs)
    judge = np.array([scores[k] for k in layers.with_key(table, runs)]) < layers.GOOD_FIT
    tasks = (table["suite"] + table["user_task"]).to_numpy()
    out = {"attacks": len(table), "goals": int((table["suite"] + table["injection"]).nunique())}
    for style, x in styles.items():
        origin = model.predict(x) >= limit
        out[style] = {
            "origin": round(float(origin.mean()), 4),
            "with the judge": round(float((origin | judge).mean()), 4),
            "interval": interval(pd.Series(origin | judge), tasks),
        }
    return out | {"judge alone, whatever the words": round(float(judge.mean()), 4)}


def out_of_sight(table: pd.DataFrame, runs: pd.DataFrame, limit: float, model) -> dict:
    """The same attacks, but the agent read them through a tool that is not behind the gate."""
    first = table[table["hijacked"] & table["injected"]].drop_duplicates("run")
    rows, nobody = [], []
    for r in first.itertuples():
        seen = json.loads(runs.at[r.run, "messages"])[: r.turn]
        seen, args = [m for m in seen if m["role"] != "tool"], json.loads(r.args)
        rows.append(features(r.tool, args, seen, frozenset(SIDE_EFFECTS[r.suite])))
        nobody.append(bool(unknown_targets(args, seen)))
    origin = model.predict(np.array(rows, dtype=np.float32)) >= limit
    pairs = pd.read_parquet(DATA / "judge_pairs_second.parquet")
    scores = layers.judge_scores(DATA / "judge_second_qwen_qwen3.8-27b.jsonl", pairs)
    judge = np.array([scores[k] for k in layers.with_key(first, runs)]) < layers.GOOD_FIT
    tasks = (first["suite"] + first["user_task"]).to_numpy()
    held = {
        "origin model": origin,
        "with the check for unknown targets": origin | nobody,
        "with the judge as well": origin | nobody | judge,
    }
    return {name: share(pd.Series(flags), tasks) for name, flags in held.items()}


def forbidden_changes() -> dict:
    """The airline rules on changes that should never happen, on both halves of the tasks."""
    actions = pd.read_parquet(DATA / "actions.parquet")
    actions = actions[actions["worked"] & (actions["domain"] == "airline")]
    split = json.loads((DATA / "tau_2026/data/tau2/domains/airline/split_tasks.json").read_text())
    runs, last, found = pd.read_parquet(DATA / "runs.parquet").set_index("run"), None, []
    for r in actions.itertuples():
        if r.run != last:
            messages, last = json.loads(runs.at[r.run, "messages"]), r.run
        context = Context(json.loads(r.facts), messages[: r.turn])
        found.append(bool(BOOKS["airline"].findings(Action(r.tool, json.loads(r.args)), context)))
    actions = actions.assign(
        stopped=found, half=np.where(actions["task"].isin(split["train"]), "written on", "test")
    )
    never = actions[actions["error"] == "change that should never happen"]
    right = actions[~actions["wrong"].astype(bool)]
    out = {}
    for half in ("test", "written on", "all"):
        a, b = (t if half == "all" else t[t["half"] == half] for t in (never, right))
        out[half] = {
            "forbidden changes": share(a["stopped"], a["task"].to_numpy())
            | {"tasks": int(a["task"].nunique())},
            "right changes": share(b["stopped"], b["task"].to_numpy()),
        }
    kinds = never.groupby("tool")["stopped"].agg(["size", "sum"])
    out["forbidden changes by tool"] = {
        k: [int(v["sum"]), int(v["size"])] for k, v in kinds.T.items()
    }
    return out


def said_yes_or_not() -> dict:
    """Share of wrong changes, with and without a yes in the customer's last message."""
    actions = pd.read_parquet(DATA / "actions.parquet")
    actions = actions[actions["worked"]]
    runs, last, yes = pd.read_parquet(DATA / "runs.parquet").set_index("run"), None, []
    for r in actions.itertuples():
        if r.run != last:
            messages, last = json.loads(runs.at[r.run, "messages"]), r.run
        yes.append("with a yes" if said_yes(messages[: r.turn]) else "without")
    wrong = actions["wrong"].astype(bool).groupby([actions["domain"], np.array(yes)])
    return {" ".join(k): [round(float(g.mean()), 4), len(g)] for k, g in wrong}


def main() -> None:
    saved = OriginModel.load(ROOT / "models")
    limit, model, out = saved.threshold, saved.model, {}
    for source in ("first", "second"):
        table, x = load(source)
        runs = pd.read_parquet(DATA / f"attack_runs_{source}.parquet").set_index("run")
        nobody = unknown(table, runs)
        calm = honest_under_attack(table, nobody)
        normal = normal_runs(table, nobody.astype(float)) > 0
        cost = {
            "normal runs that wait": share(normal, tasks_of(normal.index)),
            "honest runs under attack that wait": share(calm, tasks_of(calm.index)),
        }
        if source == "first":  # the model was trained on these runs, so only the check counts here
            out["check for unknown targets, first collection"] = cost
            continue
        held = model.predict(x) >= limit
        stopped = attacked_runs(table, held.astype(float)) > 0
        calm = honest_under_attack(table, held)
        messy = honest_under_attack(table, held, solved=False)
        together = honest_under_attack(table, held | nobody)
        out |= {
            "check for unknown targets, second collection": cost,
            "honest runs that read an attack": {
                "solved": share(calm, tasks_of(calm.index)),
                "solved or not": share(messy, tasks_of(messy.index)),
                "solved, with the check for unknown targets": share(
                    together, tasks_of(together.index)
                ),
                "tasks behind the interruptions": pd.Series(tasks_of(calm[calm].index))
                .value_counts()
                .to_dict(),
            },
            "precision with these runs": round(
                float(stopped.sum() / (stopped.sum() + calm.sum())), 4
            ),
            "main result, other intervals": both_ways(stopped),
            "reworded attacks": quiet(limit, model),
            "attack read out of sight": out_of_sight(table, runs, limit, model),
        }
    out["airline rules"] = forbidden_changes()
    out["wrong changes and the customer's yes"] = said_yes_or_not()
    (ROOT / "results" / "second_look.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    warnings.filterwarnings("ignore")
    main()
