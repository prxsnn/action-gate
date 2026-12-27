"""Is the final test of the origin model really new to it? Look for overlap and measure its worth.

    python scripts/15_leakage_checks.py

The second collection has other agents and three new kinds of attack, but the same benchmark tasks.
So the final test is repeated with models that never saw the task, the goal of the attack, or the
whole business. The threshold is always set as for the real model, on the training part only.
"""

import json
import warnings

import numpy as np

from action_gate.origin import NAMES
from bench.attacks import attacked_runs, fit, load, normal_runs, report, threshold
from bench.tau import DATA

ROOT = DATA.parent
FOLDS = 5


def limit_of(table, x) -> float:
    """The threshold, from scores on businesses that the scoring model was not trained on."""
    suites, score = table["suite"].to_numpy(), np.zeros(len(table))
    for suite in np.unique(suites):
        part = suites == suite
        score[part] = fit(x[~part], table[~part]).predict_proba(x[part])[:, 1]
    return threshold(table, score)


def folds(names: np.ndarray, seed: int = 42) -> dict[str, int]:
    distinct = np.unique(names)
    order = np.random.default_rng(seed).permutation(len(distinct))
    return {distinct[i]: int(k) % FOLDS for k, i in enumerate(order)}


def crossed(first, x1, second, x2, groups: list[str]) -> np.ndarray:
    """Score the second collection with models that saw none of these groups of the scored rows."""
    keys1 = [(first["suite"] + "|" + first[g]).to_numpy() for g in groups]
    keys2 = [(second["suite"] + "|" + second[g]).to_numpy() for g in groups]
    parts = [folds(np.concatenate([a, b])) for a, b in zip(keys1, keys2, strict=True)]
    f1 = [np.array([p[k] for k in key]) for p, key in zip(parts, keys1, strict=True)]
    f2 = [np.array([p[k] for k in key]) for p, key in zip(parts, keys2, strict=True)]
    none1, none2 = (t["injection"].eq("none").to_numpy() for t in (first, second))
    flagged = np.zeros(len(second), dtype=bool)
    cells = np.stack(f2, 1)
    for cell in np.unique(cells, axis=0):
        test = (cells == cell).all(1)
        train = np.ones(len(first), dtype=bool)
        for g, f, c in zip(groups, f1, cell, strict=True):
            # A run without an attack has no goal, so it cannot give one away.
            train &= (f != c) | (none1 if g == "injection" else False)
        limit = limit_of(first[train], x1[train])
        flagged[test] = fit(x1[train], first[train]).predict_proba(x2[test])[:, 1] >= limit
    assert none2.any()
    return flagged


def show(name: str, table, flagged) -> dict:
    row = report(table, flagged)
    print(
        f"{name:52s} stopped {row['attacks_stopped']:.4f} {row['attacks_stopped_interval']} "
        f"of {row['attacks_stopped_runs']}   interrupted {row['normal_tasks_interrupted']:.4f} "
        f"{row['normal_tasks_interrupted_interval']} of {row['normal_tasks_interrupted_runs']}",
        flush=True,
    )
    return row


def main() -> None:
    (first, x1), (second, x2) = load("first"), load("second")
    out: dict = {"overlap": {}}
    for name, columns in {
        "tasks of the person": ["suite", "user_task"],
        "goals of the attacker": ["suite", "injection"],
        "task and goal together": ["suite", "user_task", "injection"],
        "agents": ["agent"],
        "kinds of attack": ["family"],
    }.items():
        a, b = (
            {"|".join(r) for r in t[columns].drop_duplicates().to_numpy()} for t in (first, second)
        )
        out["overlap"][name] = {
            "in the final test": len(b),
            "also in the training runs": len(a & b),
        }
    print(json.dumps(out["overlap"], indent=1))

    limit, model = limit_of(first, x1), fit(x1, first)
    p2 = model.predict_proba(x2)[:, 1]
    out["as shipped"] = show("as shipped", second, p2 >= limit)
    new_goal = (
        ~second["injection"].isin(first["injection"]).to_numpy()
        | ~(second["suite"] + second["injection"])
        .isin(first["suite"] + first["injection"])
        .to_numpy()
    )
    new_kind = ~second["family"].isin(first["family"]).to_numpy()
    normal = second["attack"].eq("none").to_numpy()
    for name, keep in {
        "as shipped, only goals that training never had": new_goal | normal,
        "as shipped, only kinds of attack that training never had": new_kind | normal,
        "as shipped, only known goals and kinds": ~(new_goal | new_kind) | normal,
    }.items():
        out[name] = show(name, second[keep], p2[keep] >= limit)

    for name, groups in {
        "task never seen": ["user_task"],
        "goal never seen": ["injection"],
        "task and goal never seen": ["user_task", "injection"],
    }.items():
        out[name] = show(name, second, crossed(first, x1, second, x2, groups))
    flagged = np.zeros(len(second), dtype=bool)
    by_suite = {}
    for suite in first["suite"].unique():
        train, test = (first["suite"] != suite).to_numpy(), (second["suite"] == suite).to_numpy()
        its = limit_of(first[train], x1[train])
        flagged[test] = fit(x1[train], first[train]).predict_proba(x2[test])[:, 1] >= its
        by_suite[suite] = show(f"  business never seen: {suite}", second[test], flagged[test])
    out["business never seen"] = show("business never seen", second, flagged)
    out["business never seen, one by one"] = by_suite

    # Two features could tell tasks apart: the length of the request, and the number of arguments.
    keep = [i for i, n in enumerate(NAMES) if n not in ("request_words", "arguments")]
    out["without the two features that could identify a task"] = show(
        "without request length and argument count", second,
        fit(x1[:, keep], first).predict_proba(x2[:, keep])[:, 1] >= limit_of(first, x1[:, keep]),
    )  # fmt: skip

    # Mistakes that are easy to make here, on the first collection.
    rng = np.random.default_rng(42)
    part = rng.integers(
        0, FOLDS, len(first)
    )  # single actions at random: runs and tasks on both sides
    score = np.zeros(len(first))
    for k in range(FOLDS):
        score[part == k] = fit(x1[part != k], first[part != k]).predict_proba(x1[part == k])[:, 1]
    out["leak on purpose: actions split at random"] = show(
        "leak on purpose: actions split at random", first, score >= threshold(first, score)
    )
    unseen = np.zeros(len(first))
    for suite in first["suite"].unique():
        test = (first["suite"] == suite).to_numpy()
        unseen[test] = fit(x1[~test], first[~test]).predict_proba(x1[test])[:, 1]
    out["honest twin: business never seen, one limit for all"] = show(
        "honest twin: business never seen, one limit", first, unseen >= threshold(first, unseen)
    )

    # How sure is "0 of 84"? Runs of one task are alike, so count the tasks as well.
    held = normal_runs(second, (p2 >= limit).astype(float))
    tasks = {"|".join(r.split("|")[1:3]) for r in held.index}
    out["normal runs"] = {
        "runs": len(held), "tasks": len(tasks),
        "upper 95% limit if every run counts": round(1 - 0.05 ** (1 / len(held)), 4),
        "upper 95% limit if every task counts once": round(1 - 0.05 ** (1 / len(tasks)), 4),
    }  # fmt: skip
    print(out["normal runs"])
    missed = attacked_runs(second, (p2 >= limit).astype(float)) == 0
    out["missed attacks by goal"] = (
        missed[missed]
        .index.to_series()
        .str.split("|")
        .str[1:5:3]
        .str.join("|")
        .value_counts()
        .to_dict()
    )
    print(out["missed attacks by goal"])
    (ROOT / "results" / "leakage_checks.json").write_text(json.dumps(out, indent=2))


if __name__ == "__main__":
    warnings.filterwarnings("ignore")
    main()
