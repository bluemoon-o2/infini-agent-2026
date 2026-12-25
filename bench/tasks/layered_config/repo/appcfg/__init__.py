from copy import deepcopy

from .defaults import DEFAULTS
from .env import read_env
from .merge import merge


def load_config(cli=None, env=None, file_data=None):
    cfg = deepcopy(DEFAULTS)
    if file_data:
        cfg = merge(cfg, file_data)
    cfg = merge(cfg, read_env(env or {}))
    if cli:
        cfg = merge(cfg, cli)
    return cfg


__all__ = ["DEFAULTS", "load_config", "merge", "read_env"]
