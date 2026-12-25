class Request:
    def __init__(self, request_id, prompt, priority=0):
        self.request_id = request_id
        self.prompt = prompt
        self.priority = priority


class Scheduler:
    def __init__(self, max_batch_size: int):
        if not isinstance(max_batch_size, int) or isinstance(max_batch_size, bool) or max_batch_size <= 0:
            raise ValueError("max_batch_size must be a positive integer")
        self.max_batch_size = max_batch_size
        self._pending = []
        self._seen = set()

    def submit(self, request: Request):
        if request.request_id in self._seen:
            raise ValueError("duplicate request_id")
        self._seen.add(request.request_id)
        self._pending.append(request)

    def next_batch(self):
        batch = self._pending[: self.max_batch_size]
        self._pending = self._pending[self.max_batch_size :]
        return batch

    def pending_count(self):
        return len(self._pending)
