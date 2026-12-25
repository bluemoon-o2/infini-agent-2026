from dataclasses import dataclass


@dataclass
class RuntimeConfig:
    max_batch_size: int = 2
    cache_capacity: int = 2
