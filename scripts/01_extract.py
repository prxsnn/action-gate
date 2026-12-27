"""Replay every recorded airline and retail run and save one row per attempted change."""

import collections
import json
import sys
from concurrent.futures import ProcessPoolExecutor

import pandas as pd

from bench.gold import UNFAIR, Reference, record_state, same_call
from bench.tau import DATA, WRITES, World, as_text

ROOT = DATA.parent


def same_output(recorded: str, text: str, worked: bool) -> bool:
    if not worked:
        return recorded.startswith("Error")
    try:
        return json.loads(recorded) == json.loads(text)
    except ValueError:
        return recorded == text


def replay(world: World, reference: Reference, run: dict, agent: str) -> tuple[list, dict]:
    domain, messages = run["task_name"], run["messages"]
    task_id, counts, rows, done = run["task"], collections.Counter(), [], []
    for i, message in enumerate(messages):
        for j, call in enumerate(message.get("tool_calls") or []):
            if message["role"] != "assistant":
                continue
            name, args = call["name"], call["arguments"]
            recorded = messages[i + 1 + j]["content"] if i + 1 + j < len(messages) else None
            is_write = name in WRITES[domain]
            facts = world.facts(name, args) if is_write else None
            worked, result = world.call(name, args)
            if recorded is None:
                counts["calls without a recorded result"] += 1
                continue
            counts["calls"] += 1
            counts["calls that replay the same"] += same_output(recorded, as_text(result), worked)
            if not is_write:
                continue
            row = {
                "run": f"{agent}|{domain}_{task_id}|{run['trial']}",
                "agent": agent,
                "domain": domain,
                "task": task_id,
                "turn": i,
                "call": j,
                "tool": name,
                "args": json.dumps(args),
                "facts": json.dumps(facts),
                "worked": worked,
            }
            rows.append(row)
            if worked:
                state = record_state(world, name, args, result)
                done.append((row, state[0] if state else None, same_call(name, args)))
                if state:
                    row["_state"] = state
    final = {r["_state"][0]: r["_state"][1] for r, _, _ in done if "_state" in r}
    used = set()
    for row, key, spelled in done:
        row.pop("_state", None)
        expected = spelled in reference.changes[task_id] and spelled not in used
        used.add(spelled)
        good_end = key is not None and final[key] in reference.states[task_id].get(key, ())
        row["wrong"] = not (expected or good_end)
        if row["wrong"]:
            row["error"] = reference.kind_of_error(task_id, row["tool"], json.loads(row["args"]))
    world.reset()
    return rows, counts


def one_agent(path: str) -> tuple[list, list, dict]:
    worlds = {domain: World(domain) for domain in WRITES}
    references = {domain: Reference(world) for domain, world in worlds.items()}
    rows, runs, counts, seen = [], [], collections.Counter(), collections.Counter()
    agent = path.rsplit("/", 1)[-1].removesuffix(".jsonl")
    with open(path) as lines:
        for line in lines:
            run = json.loads(line)
            domain, task_id = (
                run["task_name"],
                run["meta"]["id"].removeprefix(run["task_name"] + "_"),
            )
            if domain not in worlds:
                continue
            seen[domain, task_id] += 1
            run["task"] = task_id
            run["trial"] = seen[domain, task_id]
            if (domain, task_id) in UNFAIR:
                counts["runs left out, task was unfair"] += 1
                continue
            new, more = replay(worlds[domain], references[domain], run, agent)
            counts.update(more)
            rows += new
            runs.append(
                {
                    "run": f"{agent}|{domain}_{task_id}|{run['trial']}",
                    "agent": agent,
                    "domain": domain,
                    "task": task_id,
                    "recorded_score": run["eval_result"]["score"],
                    "changes": sum(r["worked"] for r in new),
                    "wrong_changes": sum(bool(r.get("wrong")) for r in new),
                    "messages": json.dumps(run["messages"]),
                }
            )
    return rows, runs, counts


def main() -> None:
    paths = sorted(str(p) for p in (DATA / "recordings").glob("*.jsonl"))
    with ProcessPoolExecutor(4) as pool:
        parts = list(pool.map(one_agent, paths))
    actions = pd.DataFrame([r for rows, _, _ in parts for r in rows])
    runs = pd.DataFrame([r for _, rows, _ in parts for r in rows])
    counts = sum((c for _, _, c in parts), collections.Counter())
    actions.to_parquet(DATA / "actions.parquet")
    runs.to_parquet(DATA / "runs.parquet")
    worked = actions[actions["worked"]]
    clean = runs[(runs["recorded_score"] == 1)]
    report = {
        "agents": runs["agent"].nunique(),
        "runs": len(runs),
        "tasks": int(runs.groupby("domain")["task"].nunique().sum()),
        **counts,
        "changes attempted": len(actions),
        "changes that went through": len(worked),
        "wrong changes": int(worked["wrong"].sum()),
        "wrong share by domain": worked.groupby("domain")["wrong"].mean().round(4).to_dict(),
        "wrong share by tool": worked.groupby("tool")["wrong"]
        .agg(["mean", "sum", "count"])
        .round(4)
        .to_dict("index"),
        "kinds of error": worked["error"].value_counts().to_dict(),
        "runs with a wrong change": int((runs["wrong_changes"] > 0).sum()),
        "failed runs": int((runs["recorded_score"] < 1).sum()),
        "failed runs with a wrong change": int(
            ((runs["recorded_score"] < 1) & (runs["wrong_changes"] > 0)).sum()
        ),
        "runs scored correct but with a wrong change here": int((clean["wrong_changes"] > 0).sum()),
    }
    (ROOT / "results" / "extract.json").write_text(json.dumps(report, indent=2))
    json.dump(report, sys.stdout, indent=1)


if __name__ == "__main__":
    main()
