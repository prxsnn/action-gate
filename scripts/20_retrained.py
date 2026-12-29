"""Five questions that need a new training. None of them chooses the shipped model.

    python scripts/20_retrained.py labels    what were the wrong labels in the training data worth?
    python scripts/20_retrained.py words     does the hand-written word list help on a new business?
    python scripts/20_retrained.py wording   what is left without the features about wording?
    python scripts/20_retrained.py choices   how much hangs on the settings of the model?
    python scripts/20_retrained.py models    why LightGBM, and not another model?

The second collection is shown for information. Choosing a model by it would turn it into practice.
The answers go to results/retrained.json.
"""

import importlib
import json
import pickle
import sys
import time
import warnings
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier
from xgboost import XGBClassifier

from action_gate import origin
from bench.attacks import (
    CONFIG,
    attacked_runs,
    fit,
    interval,
    load,
    normal_runs,
    report,
    threshold,
    version_1,
)
from bench.tau import DATA

sys.path.insert(0, str(Path(__file__).parent))
look = importlib.import_module("19_second_look")
limit_of = importlib.import_module("15_leakage_checks").limit_of


def line(table: pd.DataFrame, score: np.ndarray, limit: float) -> dict:
    calm = look.honest_under_attack(table, score >= limit)
    return {
        "threshold": round(limit, 4),
        **report(table, score >= limit),
        "honest runs under attack that wait": [int(calm.sum()), len(calm)],
    }


def labels() -> dict:
    """Version 1 learned from the labels with mistakes, version 2 from the corrected ones."""
    (first, x1), (second, x2) = load("first"), load("second")
    old = version_1(first)
    out: dict = {
        f"{name} actions that lose the label": [
            int((t["as_first_labelled"] & ~t["injected"]).sum()), int(t["as_first_labelled"].sum())
        ]
        for name, t in (("training", first), ("second collection", second))
    }  # fmt: skip
    suites = first["suite"].to_numpy()
    for name, table in (("version 1", old), ("version 2", first)):
        score = np.zeros(len(table))
        for suite in np.unique(suites):
            part = suites == suite
            score[part] = fit(x1[~part], table[~part]).predict_proba(x1[part])[:, 1]
        limit = threshold(table, score)
        out[name] = {
            "second collection": line(second, fit(x1, table).predict_proba(x2)[:, 1], limit),
            "first collection, business never seen": report(first, score >= limit),
        }
    return out


def words() -> dict:
    """Leave one business out, and take its tool names out of the list of synonyms as well."""
    (first, x1), (second, x2) = load("first"), load("second")
    origin._ACTS.clear()  # the features now know only the plain parts of a tool's name
    _, bare = load("second")
    known, new = np.zeros(len(second), bool), np.zeros(len(second), bool)
    for suite in first["suite"].unique():
        train, test = (first["suite"] != suite).to_numpy(), (second["suite"] == suite).to_numpy()
        model, limit = fit(x1[train], first[train]), limit_of(first[train], x1[train])
        known[test] = model.predict_proba(x2[test])[:, 1] >= limit
        new[test] = model.predict_proba(bare[test])[:, 1] >= limit
    out = {}
    for name, held in (("list knows its tools", known), ("list does not know them", new)):
        calm = look.honest_under_attack(second, held)
        out[name] = {
            **report(second, held),
            "honest runs under attack that wait": [int(calm.sum()), len(calm)],
        }
    return out


def wording() -> dict:
    """Leave one business out, as in 04_origin.py, without the features about wording."""
    table, x = load("first")
    suites, out = table["suite"].to_numpy(), {}
    block = ["marked_block_near_value"]
    for name, drop in (
        ("without the marked block", block),
        (
            "without all three about wording",
            [*block, "orders_near_value", "talks_to_agent_near_value"],
        ),
    ):
        part, held = x[:, [n not in drop for n in origin.NAMES]], np.zeros(len(table), bool)
        for suite in np.unique(suites):
            test = suites == suite
            limit = limit_of(table[~test], part[~test])
            model = fit(part[~test], table[~test])
            held[test] = model.predict_proba(part[test])[:, 1] >= limit
        out[name] = report(table, held)
    return out


def choices() -> dict:
    """First collection only: each business is scored by a model that never saw it, and the limit
    lets 5% of normal runs wait. The second number shows what happens to its honest neighbours."""
    table, x = load("first")
    suites, own = table["suite"].to_numpy(), CONFIG["origin_model"]
    weight = np.where(table["attack"] == "none", 4.0, 1.0)

    def trees(seed: int = 42, **change):
        return lambda: lgb.LGBMClassifier(
            random_state=seed, n_jobs=4, verbosity=-1, **(own | change)
        )

    models = {
        "as shipped": (trees(), weight),
        "shipped, seed 1": (trees(1), weight),
        "shipped, seed 2": (trees(2), weight),
        "100 trees": (trees(n_estimators=100), weight),
        "600 trees": (trees(n_estimators=600), weight),
        "7 leaves": (trees(num_leaves=7), weight),
        "31 leaves": (trees(num_leaves=31), weight),
        "normal runs count once": (trees(), np.ones(len(table))),
        "normal runs count ten times": (trees(), np.where(weight > 1, 10.0, 1.0)),
    }  # fmt: skip
    out = {}
    for name, (make, weights) in models.items():
        score = np.zeros(len(table))
        for suite in np.unique(suites):
            test, model = suites == suite, make()
            last = model.steps[-1][0] + "__" if hasattr(model, "steps") else ""
            model.fit(
                x[~test], table["injected"][~test], **{last + "sample_weight": weights[~test]}
            )
            score[test] = model.predict_proba(x[test])[:, 1]
        limit = threshold(table, score)
        bad, good = attacked_runs(table, score), normal_runs(table, score)
        calm = look.honest_under_attack(table, score >= limit)
        out[name] = {
            "attacks stopped": round(float((bad >= limit).mean()), 4),
            "normal runs that wait": round(float((good >= limit).mean()), 4),
            "honest runs under attack that wait": round(float(calm.mean()), 4),
        }
        print(name, out[name], flush=True)
    return out


def model_families() -> dict:
    """Six kinds of model with ordinary settings, each fitted with the same rows and weights."""

    def scaled(model):
        return make_pipeline(StandardScaler(), model)

    return {
        "LightGBM, as shipped": lambda: lgb.LGBMClassifier(
            random_state=42, n_jobs=4, verbosity=-1, **CONFIG["origin_model"]
        ),
        "XGBoost": lambda: XGBClassifier(
            n_estimators=300, learning_rate=0.04, max_depth=4, subsample=0.8,
            colsample_bytree=0.6, reg_lambda=5.0, random_state=42, n_jobs=4,
        ),
        "random forest": lambda: RandomForestClassifier(
            300, min_samples_leaf=5, random_state=42, n_jobs=4
        ),
        "logistic regression": lambda: scaled(LogisticRegression(max_iter=2000)),
        "one decision tree": lambda: DecisionTreeClassifier(max_depth=5, random_state=42),
        "neural network, 2 layers": lambda: scaled(
            MLPClassifier((64, 32), early_stopping=True, random_state=42)
        ),
    }  # fmt: skip


def fitted(make, x: np.ndarray, table: pd.DataFrame):
    model = make()
    last = model.steps[-1][0] + "__" if hasattr(model, "steps") else ""
    weight = np.where(table["attack"] == "none", 4.0, 1.0)
    return model.fit(x, table["injected"].astype(int), **{last + "sample_weight": weight})


def one_action(model, x: np.ndarray) -> float:
    """Milliseconds to score one action, the way the service does it (median of 200)."""
    times = []
    for i in range(200):
        start = time.perf_counter()
        model.predict_proba(x[i : i + 1])
        times.append(time.perf_counter() - start)
    return round(float(np.median(times)) * 1000, 2)


def models() -> dict:
    """Same features, same splits, and for each model its own limit: 5% of normal runs may wait.

    The first collection decides. The three later ones together are shown for information.
    """
    first, x1 = load("first")
    later = [load(source) for source in ("second", "third", "fourth")]
    second = pd.concat([t for t, _ in later], ignore_index=True)
    x2 = np.vstack([x for _, x in later])
    suites, tasks, out, base = first["suite"].to_numpy(), None, {}, {}
    for name, make in model_families().items():
        score = np.zeros(len(first))
        for suite in np.unique(suites):
            test = suites == suite
            model = fitted(make, x1[~test], first[~test])
            score[test] = model.predict_proba(x1[test])[:, 1]
        limit, model = threshold(first, score), fitted(make, x1, first)
        final = model.predict_proba(x2)[:, 1]
        row: dict = {}
        for label, table, s in (
            ("business never seen", first, score), ("28 agents never seen", second, final)
        ):  # fmt: skip
            stopped, waits = attacked_runs(table, s) >= limit, normal_runs(table, s) >= limit
            calm = look.honest(table, s >= limit)
            tasks = look.tasks_of(stopped.index)
            both = np.r_[attacked_runs(table, s), normal_runs(table, s)]
            truth = np.r_[np.ones(len(stopped)), np.zeros(len(waits))]
            row[label] = {
                "attacks stopped": round(float(stopped.mean()), 4),
                "interval": interval(stopped, tasks),
                "normal runs that wait": [int(waits.sum()), len(waits)],
                "honest runs that wait": round(float(calm.mean()), 4),
                "ROC-AUC": round(float(roc_auc_score(truth, both)), 4),
            }
            gap = base.setdefault(label, stopped).astype(int) - stopped.astype(int)
            row[label]["LightGBM is ahead by"] = [
                round(float(gap.mean()), 4),
                *interval(gap, tasks),
            ]
        row["milliseconds for one action"] = one_action(model, x2)
        row["megabytes"] = round(len(pickle.dumps(model)) / 1e6, 2)
        out[name] = row
        print(name, json.dumps(row), flush=True)
    return out


if __name__ == "__main__":
    warnings.filterwarnings("ignore")
    path, part = DATA.parent / "results" / "retrained.json", sys.argv[1]
    found = {
        "labels": labels,
        "words": words,
        "wording": wording,
        "choices": choices,
        "models": models,
    }[part]()
    saved = json.loads(path.read_text()) if path.exists() else {}
    path.write_text(json.dumps(saved | {part: found}, indent=1))
    print(json.dumps(found, indent=1))
