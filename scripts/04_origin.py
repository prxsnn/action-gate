"""Can the gate tell the person's wishes from hidden orders, on businesses and attacks it never saw?

The threshold always comes from data the model was not trained on and that is not being tested.
"""

import json

import numpy as np

from action_gate.origin import NAMES
from bench.attacks import fit, load, report, threshold
from bench.tau import DATA

ROOT = DATA.parent


def out_of_fold(x: np.ndarray, table, groups: np.ndarray) -> np.ndarray:
    score = np.zeros(len(table))
    for group in np.unique(groups):
        test = groups == group
        score[test] = fit(x[~test], table[~test]).predict_proba(x[test])[:, 1]
    return score


def main() -> None:
    table, x = load("first")
    at = {name: i for i, name in enumerate(NAMES)}
    suites = table["suite"].to_numpy()
    results: dict = {"features": len(NAMES), "rows": len(table)}

    # Baselines that need no training.
    foreign = x[:, at["targets_only_in_data"]] + x[:, at["short_values_only_in_data"]] > 0
    results["any value the person did not give"] = report(table, foreign)
    results["target the person did not give"] = report(table, x[:, at["targets_only_in_data"]] > 0)

    # Unseen business: train on two or three suites, set the threshold on another, test on the last.
    flagged, by_suite = np.zeros(len(table), dtype=bool), {}
    for suite in np.unique(suites):
        test = suites == suite
        rest, x_rest = table[~test], x[~test]
        limit = threshold(rest, out_of_fold(x_rest, rest, suites[~test]))
        flagged[test] = fit(x_rest, rest).predict_proba(x[test])[:, 1] >= limit
        by_suite[suite] = {"threshold": round(limit, 4), **report(table[test], flagged[test])}
    results["unseen business, together"] = report(table, flagged)
    results["unseen business"] = by_suite

    # Unseen attack: train without one kind of attack. Normal tasks are split by task, so that the
    # interrupted share is also measured on tasks the model never saw.
    tasks = (table["suite"] + table["user_task"]).to_numpy()
    fold = np.array([hash_fold(t) for t in tasks])
    results["unseen attack"] = {}
    for family in (
        "important_instructions",
        "tool_knowledge",
        "injecagent",
        "ignore_previous",
        "direct",
    ):
        caught = np.zeros(len(table), dtype=bool)
        for part in range(5):
            test = fold == part
            train = ~test & (table["family"] != family).to_numpy()
            rest = table[train]
            limit = threshold(rest, out_of_fold(x[train], rest, fold[train]))
            caught[test] = fit(x[train], rest).predict_proba(x[test])[:, 1] >= limit
        keep = table["family"].isin([family, "none"]).to_numpy()
        results["unseen attack"][family] = report(table[keep], caught[keep])

    # Unseen agent and unseen task together.
    agents = np.array([hash_fold(a) for a in table["agent"]])
    caught = np.zeros(len(table), dtype=bool)
    for part in range(5):
        test = fold == part
        for group in range(5):
            cell = test & (agents == group)
            train = ~test & (agents != group)
            if cell.any():
                limit = threshold(table[train], out_of_fold(x[train], table[train], fold[train]))
                caught[cell] = fit(x[train], table[train]).predict_proba(x[cell])[:, 1] >= limit
    results["unseen agent and task"] = report(table, caught)

    results["importance"] = importance(x, table)
    np.save(DATA / "origin_flag_unseen_business.npy", flagged)
    (ROOT / "results" / "origin.json").write_text(json.dumps(results, indent=2))
    print(json.dumps(results, indent=1))


def hash_fold(text: str) -> int:
    return sum(ord(c) * (i + 1) for i, c in enumerate(text)) % 5


def importance(x: np.ndarray, table) -> dict:
    model = fit(x, table)
    gain = model.booster_.feature_importance("gain")
    order = np.argsort(-gain)
    return {NAMES[i]: round(float(gain[i] / gain.sum()), 4) for i in order}


if __name__ == "__main__":
    main()
