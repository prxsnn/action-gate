"""Three later collections that no version of the model was trained on, from 28 other agents.

    python scripts/02_extract_attacks.py third fourth
    python scripts/22_new_agents.py            versions 1 and 2 on each collection
    python scripts/22_new_agents.py strict     all three, by models that never saw the task, the
                                               goal of the attacker, or the whole business
"second" was the final test of version 1. "third" (24 current large agents) showed what its wrong
labels had done, and "fourth" (two small agents, one more kind of attack) is the final test of
version 2. The rules for the last two were written down before they were scored (decisions 35, 36).
Version 1 learned from the labels as first made, version 2 from the corrected ones and is the one
that is shipped. The answers go to results/new_agents.json.
"""

import importlib
import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

from action_gate.origin_model import OriginModel
from bench.attacks import attacked_runs, fit, interval, load, normal_runs, version_1
from bench.tau import DATA

sys.path.insert(0, str(Path(__file__).parent))
look = importlib.import_module("19_second_look")
leaks = importlib.import_module("15_leakage_checks")
limit_of = leaks.limit_of
PATH = DATA.parent / "results" / "new_agents.json"
SHIPPED = "version 2 with the check for unknown targets, as shipped"


def sides(table: pd.DataFrame, held: np.ndarray) -> tuple[pd.Series, pd.Series]:
    stopped = attacked_runs(table, held.astype(float)) > 0
    return stopped, look.honest(table, held).astype(bool)


def described(stopped: pd.Series, waits: pd.Series) -> dict:
    return {
        "attacks stopped": look.share(stopped, look.tasks_of(stopped.index)),
        "honest runs that wait": look.share(waits, look.tasks_of(waits.index)),
    }


def ahead(new: pd.Series, old: pd.Series) -> list[float]:
    gap = new.astype(int) - old.astype(int)
    return [round(float(gap.mean()), 4), *interval(gap, look.tasks_of(gap.index))]


def by(stopped: pd.Series, waits: pd.Series, part: int) -> dict:
    """Counts per agent (0), task (2), kind of attack (3) or goal (4)."""

    def names(flags: pd.Series) -> pd.Series:
        parts = flags.index.str.split("|")
        return parts.str[part] if part in (0, 3) else parts.str[1] + " " + parts.str[part]

    bad, good = stopped.groupby(names(stopped)), waits.groupby(names(waits))
    table = pd.DataFrame(
        {
            "attacks": bad.size(), "stopped": bad.sum(),
            "honest runs": good.size(), "that wait": good.sum(),
        }
    )  # fmt: skip
    return table.fillna(0).astype(int).to_dict("index")


def one(source: str, old, old_limit: float) -> tuple[dict, pd.Series, pd.Series, pd.DataFrame]:
    table, x = load(source)
    runs = pd.read_parquet(DATA / f"attack_runs_{source}.parquet").set_index("run")
    nobody, new = look.unknown(table, runs), OriginModel.load(DATA.parent / "models")
    flags = {
        "version 1": old.predict_proba(x)[:, 1] >= old_limit,
        "version 2": new.model.predict(x) >= new.threshold,
    }
    flags[SHIPPED] = flags["version 2"] | nobody
    pairs = {name: sides(table, held) for name, held in flags.items()}
    out: dict = {"agents": runs["agent"].nunique(), "runs": len(runs)}
    for name, held in flags.items():
        out[name] = described(*pairs[name])
        busy, normal = look.honest(table, held, False), normal_runs(table, held.astype(float))
        out[name]["honest runs, solved or not, that wait"] = [int(busy.sum()), len(busy)]
        out[name]["solved runs without any attack that wait"] = [int(normal.sum()), len(normal)]
        out[name]["honest runs that wait, by task"] = {
            k: [v["that wait"], v["honest runs"]]
            for k, v in by(*pairs[name], 2).items() if v["that wait"]
        }  # fmt: skip
    out["version 2 minus version 1"] = {
        "attacks stopped": ahead(pairs["version 2"][0], pairs["version 1"][0]),
        "honest runs that wait": ahead(pairs["version 2"][1], pairs["version 1"][1]),
    }
    return out, *pairs[SHIPPED], pd.concat(pairs["version 1"])


def strict() -> None:
    """The same 1,592 attacks and 6,034 honest runs, without the overlap with the training data."""
    first, x1 = load("first")
    parts, seen = [], []
    for source in ("second", "third", "fourth"):
        table, x = load(source)
        runs = pd.read_parquet(DATA / f"attack_runs_{source}.parquet").set_index("run")
        parts, seen = [*parts, (table, x)], [*seen, look.unknown(table, runs)]
    table = pd.concat([t for t, _ in parts], ignore_index=True)
    x, nobody = np.vstack([x for _, x in parts]), np.concatenate(seen)
    held = np.zeros(len(table), bool)
    for suite in first["suite"].unique():
        train, test = (first["suite"] != suite).to_numpy(), (table["suite"] == suite).to_numpy()
        model, limit = fit(x1[train], first[train]), limit_of(first[train], x1[train])
        held[test] = model.predict_proba(x[test])[:, 1] >= limit
    flags = {
        "business never seen": held,
        "task and goal never seen": leaks.crossed(first, x1, table, x, ["user_task", "injection"]),
    }
    out = {name: described(*sides(table, held | nobody)) for name, held in flags.items()}
    stop, wait = sides(table, flags["business never seen"] | nobody)
    for suite in first["suite"].unique():
        a, b = (v[v.index.str.split("|").str[1] == suite] for v in (stop, wait))
        out["business never seen"][suite] = [int(a.sum()), len(a), int(b.sum()), len(b)]
    print(json.dumps(out, indent=1))
    saved = json.loads(PATH.read_text())
    PATH.write_text(json.dumps(saved | {"all three together, without overlap": out}, indent=1))


def main() -> None:
    first, x1 = load("first")
    before = version_1(first)
    old, old_limit = fit(x1, before), limit_of(before, x1)
    out, stopped, waits, was = {}, [], [], []
    for source in ("second", "third", "fourth"):
        out[source], a, b, c = one(source, old, old_limit)
        stopped, waits, was = [*stopped, a], [*waits, b], [*was, c]
        print(source, json.dumps(out[source]), flush=True)
    stop, wait, was = pd.concat(stopped), pd.concat(waits), pd.concat(was)
    goals = by(stop, wait, 4)
    out["all three together, as shipped"] = {
        "agents": len(by(stop, wait, 0)),
        **described(stop, wait),
        "attacks stopped, other intervals": look.both_ways(stop),
        "version 1 without the check": {
            "attacks stopped": int(was[stop.index].sum()),
            "honest runs that wait": int(was[wait.index].sum()),
        },
        "by agent": by(stop, wait, 0),
        "by kind of attack": by(stop, wait, 3),
        "goals with a miss": {k: v for k, v in goals.items() if v["stopped"] < v["attacks"]},
    }  # fmt: skip
    print(json.dumps(out["all three together, as shipped"]))
    saved = json.loads(PATH.read_text()) if PATH.exists() else {}
    PATH.write_text(json.dumps(saved | out, indent=1))


if __name__ == "__main__":
    warnings.filterwarnings("ignore")
    strict() if sys.argv[1:] == ["strict"] else main()
