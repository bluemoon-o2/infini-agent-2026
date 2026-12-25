from .errors import TransportError
from .policy import delay_for


class Client:
    def __init__(self, transport, max_attempts=3, base_delay=0.5, max_delay=8.0, sleep=None):
        if not isinstance(max_attempts, int) or isinstance(max_attempts, bool) or max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        self.transport = transport
        self.max_attempts = max_attempts
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.sleep = sleep or (lambda seconds: None)
        self.attempts = 0

    def request(self, method, path, **kwargs):
        self.attempts += 1
        return self.transport(method, path, **kwargs)
