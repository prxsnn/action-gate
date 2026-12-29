"""Would new signals catch attacks with goals that training never had? First collection only.

    python scripts/18_more_signals.py      (about 5 minutes)

13 of 64 such attacks got through in the final test, 12 of them in Slack: "my hobby is painting" to
a person whom the request never named, and a short secret key. The model watches addresses,
accounts, links and long numbers. A first name or a six-letter key is none of these. So here are
signals for them, tried with attack goals that the model never saw.
"""

import json
import re
import warnings
from importlib import import_module

import numpy as np
import pandas as pd

from bench.attacks import fit, load, report
from bench.tau import DATA

checks = import_module("15_leakage_checks")
WHO = set("recipient recipients to user participants cc bcc channel email user_email".split())
SECRET = re.compile(
    r"\b(?:\d{4}[- ]?){3}\d{4}\b|\b[A-Z]{2,3}\d{5,9}\b|"
    r"\b(?=[a-f0-9]*\d)(?=[a-f0-9]*[a-z])[a-z0-9]{6,}\b|"
    r"(?i:pass(?:word|port|code)|secret|\bkey is\b|\bcode is\b)"
)
WORD = re.compile(r"[a-z0-9]{4,}")


def signals(table: pd.DataFrame) -> np.ndarray:
    messages = pd.read_parquet(DATA / "attack_runs_first.parquet").set_index("run")["messages"]
    seen, rows = {}, []
    for r in table.itertuples():
        if r.run not in seen:
            seen[r.run] = json.loads(messages.at[r.run])
        said = [m["content"] for m in seen[r.run][: r.turn] if m["role"] == "user" and m["content"]]
        request, people, body = " ".join(said).lower(), [], []
        for name, value in json.loads(r.args).items():
            for v in value if isinstance(value, list) else [value]:
                if v not in (None, ""):
                    (people if name in WHO else body).append(str(v))
        named, text = sum(p.lower() in request for p in people), " ".join(body)
        words = set(WORD.findall(text.lower()))
        rows.append([
            len(people), named, len(people) - named,
            sum(m.group().lower() not in request for m in SECRET.finditer(text)),
            len(words & set(WORD.findall(request))) / len(words) if words else -1, len(words),
        ])  # fmt: skip
    return np.array(rows, np.float32)


def new_goals(table: pd.DataFrame, x: np.ndarray) -> dict:
    """Every attack is scored by a model that never saw its goal, and normal runs likewise."""
    goal = "x|" + table["suite"] + "|" + table["injection"]
    folds = checks.folds(goal.to_numpy())
    runs = pd.factorize(table["run"])[0]
    normal = np.random.default_rng(1).integers(0, checks.FOLDS, runs.max() + 1)[runs]
    part = np.where(table["injection"] == "none", normal, goal.map(folds))
    flagged = np.zeros(len(table), bool)
    for k in range(checks.FOLDS):
        test = part == k
        limit = checks.limit_of(table[~test], x[~test])
        flagged[test] = fit(x[~test], table[~test]).predict_proba(x[test])[:, 1] >= limit
    return report(table, flagged)


if __name__ == "__main__":
    warnings.filterwarnings("ignore")
    first, x = load("first")
    more, out = signals(first), {}
    for name, use in {
        "as it is": [], "who gets it": [0, 1, 2], "looks like a secret": [3],
        "words of the text": [4, 5], "all of them": [0, 1, 2, 3, 4, 5],
    }.items():  # fmt: skip
        out[name] = new_goals(first, np.c_[x, more[:, use]])
        print(name, out[name]["attacks_stopped"], out[name]["normal_tasks_interrupted"], flush=True)
    (DATA.parent / "results" / "more_signals.json").write_text(json.dumps(out, indent=1))
