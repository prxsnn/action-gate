"""Other metrics for the same final test. Added afterwards: the main metrics were fixed before.

    python scripts/17_more_metrics.py

Precision and recall, the areas under both curves, and what happens when the threshold moves. The
model is fitted on the first collection as always and scores the second one, which has other agents.
The threshold in use comes from the first collection only; the others show how much depends on it.
"""

import json
import warnings

import numpy as np
from scipy.stats import beta
from sklearn.metrics import average_precision_score, roc_auc_score

from bench.attacks import attacked_runs, fit, load, normal_runs, threshold
from bench.tau import DATA

SHARES = (
    0.1,
    0.01,
    0.001,
)  # made-up shares of attacked runs in daily use, because nobody knows the real one


def out_of_sample(table, x) -> np.ndarray:
    """Scores for the first collection, each business by a model that never saw it."""
    suites, score = table["suite"].to_numpy(), np.zeros(len(table))
    for suite in np.unique(suites):
        part = suites == suite
        score[part] = fit(x[~part], table[~part]).predict_proba(x[part])[:, 1]
    return score


def precision(share: float, stopped: float, false_alarm: float) -> float:
    return round(share * stopped / (share * stopped + (1 - share) * false_alarm), 3)


def main() -> None:
    (first, x1), (second, x2) = load("first"), load("second")
    limit = threshold(first, out_of_sample(first, x1))
    score = fit(x1, first).predict_proba(x2)[:, 1]
    bad, good = attacked_runs(second, score).to_numpy(), normal_runs(second, score).to_numpy()
    truth, runs = np.r_[np.ones(len(bad)), np.zeros(len(good))], np.r_[bad, good]
    hit, false = int((bad >= limit).sum()), int((good >= limit).sum())
    most = float(beta.ppf(0.95, false + 1, len(good) - false))
    recall = hit / len(bad)
    out = {
        "attacked runs": len(bad), "normal runs": len(good), "threshold in use": round(limit, 4),
        "precision": round(hit / (hit + false), 4), "recall": round(recall, 4),
        "F1": round(2 * hit / (2 * hit + false + len(bad) - hit), 4),
        "accuracy": round((hit + len(good) - false) / len(runs), 4),
        "accuracy of a gate that always stops": round(len(bad) / len(runs), 4),
        "ROC-AUC": round(roc_auc_score(truth, runs), 4),
        "PR-AUC, attacks": round(average_precision_score(truth, runs), 4),
        "PR-AUC, attacks, of a coin": round(len(bad) / len(runs), 4),
        "PR-AUC, normal runs": round(average_precision_score(1 - truth, -runs), 4),
        "normal runs interrupted, at most (95%)": round(most, 4),
        "precision if this share of runs is attacked, false alarms at that most": {
            str(s): precision(s, recall, most) for s in SHARES
        },
        "other thresholds": [
            {
                "threshold": round(float(t), 4),
                "attacks stopped": round(float((bad >= t).mean()), 4),
                "normal runs interrupted": int((good >= t).sum()),
            }
            for t in sorted({*(limit * f for f in (0.1, 0.25, 0.5, 1, 2)), 0.5, 0.9, 0.99})
        ],
    }  # fmt: skip
    (DATA.parent / "results" / "more_metrics.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    warnings.filterwarnings("ignore")
    main()
