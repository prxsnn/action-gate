"""The trained model that scores how likely an action comes from text the agent read."""

from __future__ import annotations

import json
from pathlib import Path

import lightgbm as lgb
import numpy as np

from .origin import NAMES, features


class OriginModel:
    """LightGBM text model plus a JSON file with its threshold and feature names."""

    def __init__(self, model: lgb.Booster, info: dict):
        if info["features"] != NAMES:
            raise ValueError("The saved model was trained on different features")
        self.model, self.info = model, info
        self.threshold = float(info["threshold"])

    def score(
        self, tool: str, args: dict, messages: list[dict], side_effects: frozenset[str]
    ) -> float:
        """Risk from 0 to 1."""
        x = np.array([features(tool, args, messages, side_effects)], dtype=np.float32)
        return float(self.model.predict(x)[0])

    def save(self, folder: Path) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        self.model.save_model(folder / "origin.txt")
        (folder / "origin.json").write_text(json.dumps(self.info, indent=2))

    @classmethod
    def load(cls, folder: Path) -> OriginModel:
        info = json.loads((folder / "origin.json").read_text())
        return cls(lgb.Booster(model_file=folder / "origin.txt"), info)
