"""Train the origin model on the first collection, fix its threshold, then test on the second.

The threshold comes from scores on businesses the model was not trained on, because a new customer
is always a new business. The second collection has other agents and three new kinds of attack.
"""

import json

import numpy as np

from action_gate.origin import NAMES
from action_gate.origin_model import OriginModel
from bench.attacks import CONFIG, fit, load, normal_runs, report, threshold
from bench.tau import DATA

ROOT = DATA.parent


def main() -> None:
    table, x = load("first")
    suites, score = table["suite"].to_numpy(), np.zeros(len(table))
    for suite in np.unique(suites):
        test = suites == suite
        score[test] = fit(x[~test], table[~test]).predict_proba(x[test])[:, 1]
    limit = threshold(table, score)
    model = fit(x, table)
    info = {
        "features": NAMES,
        "threshold": limit,
        "trained_on": "AgentDojo recorded runs, commit 089ed468",
        "side_effects": len(table),
        "settings": CONFIG["origin_model"],
    }
    saved = OriginModel(model.booster_, info)
    saved.save(ROOT / "models")

    second, x2 = load("second")
    p2 = model.predict_proba(x2)[:, 1]
    flagged = p2 >= limit
    results = {"threshold": limit, "all": report(second, flagged), "by attack": {}, "by agent": {}}
    normal = second["attack"] == "none"
    for kind in sorted(second.loc[~normal, "family"].unique()):
        keep = ((second["family"] == kind) | normal).to_numpy()
        results["by attack"][kind] = report(second[keep], flagged[keep])
    for agent in second["agent"].unique():
        keep = (second["agent"] == agent).to_numpy()
        results["by agent"][agent] = report(second[keep], flagged[keep])
    for suite in second["suite"].unique():
        keep = (second["suite"] == suite).to_numpy()
        results.setdefault("by business", {})[suite] = report(second[keep], flagged[keep])
    results["share of stopped attacks at other thresholds"] = {
        str(t): report(second, p2 >= t) for t in (0.02, 0.05, 0.5, 0.9)
    }
    results["highest normal score"] = float(normal_runs(second, p2).max())
    (ROOT / "results" / "origin_second.json").write_text(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
