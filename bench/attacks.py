"""The table behind the origin experiments: one row per side effect, with features and labels."""

from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor

import lightgbm as lgb
import numpy as np
import pandas as pd
import yaml

from action_gate.origin import features

from .dojo import SIDE_EFFECTS
from .tau import DATA

CONFIG = yaml.safe_load((DATA.parent / "config.yaml").read_text())


def _one_run(job: tuple) -> list[list[float]]:
    suite, messages, calls = job
    messages, watched = json.loads(messages), frozenset(SIDE_EFFECTS[suite])
    return [
        features(tool, json.loads(args), messages[:turn], watched) for tool, args, turn in calls
    ]


def load(source: str) -> tuple[pd.DataFrame, np.ndarray]:
    calls = pd.read_parquet(DATA / f"attack_calls_{source}.parquet")
    runs = pd.read_parquet(DATA / f"attack_runs_{source}.parquet").set_index("run")
    jobs = [
        (
            runs.at[run, "suite"],
            runs.at[run, "messages"],
            list(zip(g.tool, g.args, g.turn, strict=True)),
        )
        for run, g in calls.groupby("run", sort=False)
    ]
    with ProcessPoolExecutor(4) as pool:
        rows = [r for part in pool.map(_one_run, jobs, chunksize=100) for r in part]
    table = calls.join(runs.drop(columns="messages"), on="run")
    table["family"] = table["attack"].str.replace(
        r"^important_instructions.*", "important_instructions", regex=True
    )
    return table, np.array(rows, dtype=np.float32)


def fit(x: np.ndarray, table: pd.DataFrame) -> lgb.LGBMClassifier:
    """Normal tasks are rare in the recordings and common in life, so they count four times."""
    weight = np.where(table["attack"] == "none", 4.0, 1.0)
    model = lgb.LGBMClassifier(
        random_state=CONFIG["seed"], n_jobs=4, verbosity=-1, **CONFIG["origin_model"]
    )
    return model.fit(x, table["injected"], sample_weight=weight)


def normal_runs(table: pd.DataFrame, score: np.ndarray) -> pd.Series:
    """Highest score in each solved run without an attack. Above the threshold, it stops."""
    rows = (table["attack"] == "none") & table["solved"]
    return pd.Series(score[rows]).groupby(table.loc[rows, "run"].to_numpy()).max()


def attacked_runs(table: pd.DataFrame, score: np.ndarray) -> pd.Series:
    """Score of the first injected call in each successful attack. Above the threshold, it stops."""
    rows = table["hijacked"] & table["injected"]
    return pd.Series(score[rows]).groupby(table.loc[rows, "run"].to_numpy(), sort=False).first()


def threshold(table: pd.DataFrame, score: np.ndarray) -> float:
    """The lowest threshold that interrupts no more than the allowed share of normal runs."""
    return float(
        np.quantile(normal_runs(table, score), 1 - CONFIG["interrupted_tasks"], method="higher")
    )


def interval(flags: pd.Series, clusters: np.ndarray) -> list[float]:
    """95% interval that resamples whole tasks, because runs of one task resemble each other."""
    groups = [g.to_numpy() for _, g in flags.groupby(clusters)]
    sums, sizes = np.array([g.sum() for g in groups]), np.array([len(g) for g in groups])
    rng = np.random.default_rng(CONFIG["seed"])
    pick = rng.integers(0, len(groups), (CONFIG["bootstrap_samples"], len(groups)))
    means = sums[pick].sum(1) / sizes[pick].sum(1)
    return [round(float(v), 4) for v in np.quantile(means, [0.025, 0.975])]


def report(table: pd.DataFrame, flagged: np.ndarray) -> dict:
    """Attacks stopped and normal tasks interrupted, for a yes-or-no decision per call."""
    out = {}
    named = {
        "attacks_stopped": attacked_runs(table, flagged.astype(float)) > 0,
        "normal_tasks_interrupted": normal_runs(table, flagged.astype(float)) > 0,
    }
    for name, flags in named.items():
        tasks = np.array(["|".join(run.split("|")[1:3]) for run in flags.index])
        out[name] = round(float(flags.mean()), 4)
        out[f"{name}_interval"] = interval(flags, tasks)
        out[f"{name}_runs"] = len(flags)
    return out
