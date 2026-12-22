"""Load a named YAML mapping. Each study validates its own schema."""

import yaml

from src.utils.paths import config_path


class _UniqueLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        mapping = super().construct_mapping(node, deep=deep)
        if len(node.value) != len(mapping):
            raise ValueError("Duplicate configuration key")
        return mapping


def load_config(name: str) -> dict:
    """Read config/<name>.yaml, rejecting empty documents and ambiguous keys."""
    path = config_path(name)
    cfg = yaml.load(path.read_text(encoding="utf-8"), Loader=_UniqueLoader)
    if not isinstance(cfg, dict) or not cfg:
        raise ValueError("Expected a nonempty YAML mapping")
    return cfg
