"""Versioned, local model artifact persistence."""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

import joblib


def save_model(model, model_name: str, horizon: int, feature_names: list[str] | tuple[str, ...],
               metrics: dict, artifact_dir: str | Path = "artifacts") -> dict:
    if horizon < 1:
        raise ValueError("horizon must be positive")
    safe_name = re.sub(r"[^a-zA-Z0-9_-]", "_", model_name)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    version = f"{safe_name}_h{horizon}_{timestamp}"
    root = Path(artifact_dir)
    root.mkdir(parents=True, exist_ok=True)
    model_path = root / f"{version}.joblib"
    metadata_path = root / f"{version}.json"
    joblib.dump(model, model_path)
    metadata = {"model_name": model_name, "version": version, "horizon": horizon,
                "feature_names": list(feature_names), "metrics": metrics,
                "created_at": timestamp, "artifact_file": model_path.name}
    metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return metadata


def load_model(artifact_path: str | Path):
    path = Path(artifact_path)
    if not path.is_file():
        raise FileNotFoundError(f"Model artifact not found: {path}")
    return joblib.load(path)
