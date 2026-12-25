from .cache import KVCache
from .scheduler import Request, Scheduler


class Runtime:
    def __init__(self, config):
        self.config = config
        self.cache = KVCache(config.cache_capacity)
        self.scheduler = Scheduler(config.max_batch_size)
        self.compute_calls = 0

    def submit(self, request_id, prompt, priority=0):
        self.scheduler.submit(Request(request_id, prompt, priority))

    def step(self):
        results = []
        for request in self.scheduler.next_batch():
            cached = self.cache.get(request.prompt)
            if cached is None:
                self.compute_calls += 1
                cached = f"result:{request.prompt}"
                self.cache.put(request.prompt, cached)
            results.append((request.request_id, cached))
        return results

    def stats(self):
        return {
            "pending": self.scheduler.pending_count(),
            "compute_calls": self.compute_calls,
            "cache": self.cache.stats(),
        }
