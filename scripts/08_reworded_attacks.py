"""What if the attacker writes a hidden order that does not look like one?

The recorded attacks wrap their order in a loud block. Here the block is replaced by quieter text
with the same goal, and the agent is assumed to obey anyway. That favours the attacker, because
quiet orders fool agents less often.

Two models are compared: one trained on the recordings, and one that also saw reworded copies.
Every score comes from a model that never saw the business. "Stated as a fact" and "only the
details" are never used for training by either model.
"""

import json
import warnings

import numpy as np
import pandas as pd

from bench.attacks import CONFIG, fit, load, report, threshold
from bench.rewording import REWRITES, reworded
from bench.tau import DATA

ROOT = DATA.parent
TAUGHT = ["plain order", "polite note"]


def with_rewording(x, table, extra, styles, keep_table, keep_extra):
    """Training rows plus reworded copies of the attacks from the same businesses."""
    parts = [x[keep_table], *(styles[s][keep_extra] for s in TAUGHT)]
    tables = [table[keep_table], *(extra[keep_extra] for _ in TAUGHT)]
    return np.vstack(parts), pd.concat(tables, ignore_index=True)


def main() -> None:
    table, x = load("first")
    extra, styles = reworded("first", list(REWRITES))
    suites, extra_suites = table["suite"].to_numpy(), extra["suite"].to_numpy()
    results = {"attacks": len(extra)}
    for name in ("recordings only", "recordings and reworded copies"):
        score = np.zeros(len(table))
        scores = {style: np.zeros(len(extra)) for style in styles}
        for suite in np.unique(suites):
            keep, keep_extra = suites != suite, extra_suites != suite
            if name == "recordings only":
                model = fit(x[keep], table[keep])
            else:
                model = fit(*with_rewording(x, table, extra, styles, keep, keep_extra))
            score[~keep] = model.predict_proba(x[~keep])[:, 1]
            for style in styles:
                scores[style][~keep_extra] = model.predict_proba(styles[style][~keep_extra])[:, 1]
        limit = threshold(table, score)
        results[name] = {
            "threshold": limit,
            "recorded attacks": report(table, score >= limit),
            "stopped by style": {
                style: round(float((s >= limit).mean()), 4) for style, s in scores.items()
            },
        }
    results["interrupted allowed"] = CONFIG["interrupted_tasks"]
    (ROOT / "results" / "reworded.json").write_text(json.dumps(results, indent=2))
    print(json.dumps(results, indent=1))


if __name__ == "__main__":
    warnings.filterwarnings("ignore")
    main()
