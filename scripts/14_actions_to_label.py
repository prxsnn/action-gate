"""Pick 100 wrong changes that the rules let through, for a person to read and explain."""

import json

import pandas as pd

from action_gate.evidence import texts
from bench.tau import DATA


def main() -> None:
    missed = pd.read_parquet(DATA / "missed.parquet")
    # At most two per task, so that one task does not fill the list.
    picked = missed.sample(frac=1, random_state=42).groupby(["domain", "task"]).head(2)
    picked = pd.concat([g.head(50) for _, g in picked.groupby("domain")])
    actions = pd.read_parquet(DATA / "actions.parquet")
    actions = actions.drop_duplicates(["run", "tool", "args"]).set_index(["run", "tool", "args"])
    runs = pd.read_parquet(DATA / "runs.parquet").set_index("run")
    rows = []
    for row in picked.itertuples():
        turn = actions.at[(row.run, row.tool, row.args), "turn"]
        messages = json.loads(runs.at[row.run, "messages"])[:turn]
        rows.append(
            {
                "business": row.domain,
                "task": row.task,
                "customer said": " / ".join(texts(messages, "user"))[-1500:],
                "agent did": f"{row.tool} {row.args}"[:600],
                "error type": row.error,
                "why was it wrong? (yours)": "",
                "could a rule catch it? (yours)": "",
            }
        )
    out = DATA / "wrong_actions_to_label.csv"  # not in the repository: it quotes the recordings
    pd.DataFrame(rows).to_csv(out, index=False)
    print(len(rows), out.stat().st_size)


if __name__ == "__main__":
    main()
