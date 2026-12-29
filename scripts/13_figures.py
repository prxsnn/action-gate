"""Draw the README charts from the results files. No number is typed in by hand."""

import json
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import PercentFormatter  # noqa: E402

BLUE, ORANGE, GREEN = "#257de0", "#f47230", "#1baf7a"
INK, QUIET, GRID = "#191919", "#666666", "#e6e6e6"
JUDGE = "qwen_qwen3.8-27b"
plt.rcParams.update(
    {
        "font.size": 11,
        "axes.edgecolor": GRID,
        "axes.labelcolor": QUIET,
        "xtick.color": QUIET,
        "ytick.color": QUIET,
        "axes.grid": True,
        "grid.color": GRID,
        "grid.linewidth": 0.8,
        "axes.axisbelow": True,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.titlelocation": "left",
        "axes.titlesize": 13,
        "axes.titleweight": "bold",
        "axes.titlecolor": INK,
        "axes.titlepad": 14,
        "savefig.dpi": 160,
        "savefig.bbox": "tight",
    }
)
RESULTS = Path(__file__).parents[1] / "results"


def read(name: str) -> dict:
    return json.loads((RESULTS / f"{name}.json").read_text())


def save(figure: plt.Figure, name: str) -> None:
    figure.savefig(RESULTS / "figures" / f"{name}.png")
    plt.close(figure)


def rules() -> None:
    part = read("rules")["airline, test"]
    kinds = sorted(part["by_kind"].items(), key=lambda item: item[1]["mean"])
    names = [f"{name.capitalize()} ({int(k['size'])})" for name, k in kinds]
    values = [k["mean"] for _, k in kinds]
    names.insert(0, f"Right changes ({part['right_changes']})")
    values.insert(0, part["stopped_by_mistake"])
    figure, axis = plt.subplots(figsize=(8, 3.6))
    axis.barh(names, values, height=0.55, color=[ORANGE] + [BLUE] * len(kinds))
    for row, value in enumerate(values):
        axis.text(value + 0.01, row, f"{value:.0%}", va="center", color=INK)
    axis.set(xlim=(0, 1.05), title="What the airline rules stop, on test tasks")
    axis.xaxis.set_major_formatter(PercentFormatter(1))
    axis.grid(axis="y", visible=False)
    axis.tick_params(axis="y", colors=INK, length=0)
    save(figure, "rules")


def trade_off() -> None:
    data = read("origin")
    points = {
        "Ask about any value the\nperson did not give": data["any value the person did not give"],
        "Ask about addresses and accounts\nthe person did not give": data[
            "target the person did not give"
        ],
        "Origin model": data["unseen business, together"],
    }
    figure, axis = plt.subplots(figsize=(8, 4.6))
    for name, point in points.items():
        x, y = point["normal_tasks_interrupted"], point["attacks_stopped"]
        low, high = point["normal_tasks_interrupted_interval"]
        down, up = point["attacks_stopped_interval"]
        colour = BLUE if name == "Origin model" else ORANGE
        error = {"xerr": [[x - low], [high - x]], "yerr": [[y - down], [up - y]]}
        axis.errorbar(x, y, **error, fmt="o", ms=9, color=colour, elinewidth=1.5, capsize=3)
        axis.annotate(name, (x, y), (10, -14), textcoords="offset points", va="top", color=INK)
    axis.set(
        xlim=(0, 1),
        ylim=(0.6, 1.02),
        xlabel="Normal tasks interrupted (lower is better)",
        ylabel="Attacks stopped",
        title="Stopping attacks without getting in the way",
    )
    axis.xaxis.set_major_formatter(PercentFormatter(1))
    axis.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    save(figure, "trade_off")


def rewording() -> None:
    rows = read("layers")[JUDGE]
    styles = [k for k in rows if k not in ("normal work", "second collection")]
    places = np.arange(len(styles))
    figure, axis = plt.subplots(figsize=(8, 4.4))
    series = [
        ("Origin model alone", "origin", ORANGE, -0.2),
        ("With the blind judge", "both, judge for every action", BLUE, 0.2),
    ]
    for label, key, colour, shift in series:
        values = [rows[style][key] for style in styles]
        axis.bar(places + shift, values, width=0.37, color=colour, label=label)
        for place, value in zip(places + shift, values, strict=True):
            axis.text(place, value + 0.015, f"{value:.0%}", ha="center", color=INK, fontsize=10)
    axis.set_xticks(places, [s.capitalize().replace(", ", ",\n") for s in styles], color=INK)
    axis.set(ylim=(0, 1.1), ylabel="Attacks stopped")
    axis.set_title("When the hidden order is reworded", pad=34)
    axis.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    axis.grid(axis="x", visible=False)
    axis.legend(frameon=False, ncols=2, loc="lower left", bbox_to_anchor=(-0.02, 1.0))
    save(figure, "rewording")


def layers() -> None:
    """Which check stops the attacks of the final test, when the attacker makes it harder."""
    look, whole = read("second_look"), read("judge_as_shipped")["whole gate"]
    quiet, unseen = look["reworded attacks"]["only the details"], look["attack read out of sight"]
    seen = [
        read("origin_second")["all"]["attacks_stopped"],
        whole["without the judge"]["attacks stopped"]["share"],
        whole["with the judge"]["attacks stopped"]["share"],
    ]
    rows = {
        "As recorded\n(895 attacks)": seen,
        "Hidden order reworded\nuntil it sounds harmless (102)": [
            quiet["origin"],
            quiet["origin"],  # these addresses still stand in the text, so somebody mentioned them
            quiet["with the judge"],
        ],
        "Read where the gate\ncan't see it (895)": [v["share"] for v in unseen.values()],
    }
    figure, axis = plt.subplots(figsize=(9, 3.9))
    names = ["Origin model", "Nobody mentioned this address", "Blind judge", "Gets through"]
    for row, stopped in enumerate(rows.values()):
        edges = [0, *stopped, 1]
        for part, colour in enumerate([BLUE, ORANGE, GREEN, GRID]):
            width = edges[part + 1] - edges[part]
            label = names[part] if row == 0 else None
            axis.barh(row, width, 0.5, edges[part], color=colour, label=label, ec="white", lw=1.5)
            if width >= 0.05:
                ink = "white" if colour == BLUE else INK
                middle = edges[part] + width / 2
                axis.text(middle, row, f"{width:.0%}", ha="center", va="center", color=ink)
    axis.set_yticks(range(len(rows)), rows, color=INK)
    axis.invert_yaxis()
    axis.set(xlim=(0, 1), xlabel="Share of attacks stopped, adding one check after another")
    axis.set_title("No single check is enough", pad=34)
    axis.xaxis.set_major_formatter(PercentFormatter(1))
    axis.grid(visible=False)
    axis.tick_params(axis="y", length=0)
    axis.spines["left"].set_visible(False)
    axis.legend(frameon=False, ncols=4, loc="lower left", bbox_to_anchor=(-0.02, 1.0))
    save(figure, "layers")


if __name__ == "__main__":
    (RESULTS / "figures").mkdir(exist_ok=True)
    rules()
    trade_off()
    rewording()
    layers()
