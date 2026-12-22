"""The synthetic example's complete schema. Define study-specific schemas separately."""

import math
import re

import yaml

from src.utils.paths import config_path


class _UniqueLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        mapping = super().construct_mapping(node, deep=deep)
        if len(node.value) != len(mapping):
            raise ValueError("Duplicate configuration key")
        return mapping


def load_config(name="experiment0/example"):
    cfg = yaml.load(config_path(name).read_text(encoding="utf-8"), Loader=_UniqueLoader)
    fields = {"version", "seed", "draws", "batch_size", "baseline", "variants"}
    if not isinstance(cfg, dict) or set(cfg) != fields:
        raise ValueError("Unexpected or missing experiment settings")
    if not isinstance(cfg["version"], str) or not re.fullmatch(
        "[a-z][a-z0-9-]*-v[1-9][0-9]*", cfg["version"]
    ):
        raise ValueError("Use a version such as synthetic-v1")
    if any(type(cfg[k]) is not int or cfg[k] < 1 for k in ("draws", "batch_size", "seed")):
        raise ValueError("Positive integer seed, draws and batch_size required")
    if type(cfg["baseline"]) not in (float, int) or not math.isfinite(cfg["baseline"]):
        raise ValueError("Invalid baseline")
    names = set()
    if not isinstance(cfg["variants"], list) or not cfg["variants"]:
        raise ValueError("Missing variants")
    for row in cfg["variants"]:
        if (
            not isinstance(row, list)
            or len(row) != 3
            or not isinstance(row[0], str)
            or not row[0].strip()
            or row[0] in names
            or any(type(x) not in (float, int) or not math.isfinite(x) for x in row[1:])
            or row[2] <= 0
        ):
            raise ValueError("Expected distinct [name, mean, positive standard deviation] rows")
        names.add(row[0])
    return cfg
