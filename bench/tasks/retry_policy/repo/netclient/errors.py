class TransportError(Exception):
    def __init__(self, message, status=None, retryable=True, retry_after=None):
        super().__init__(message)
        self.status = status
        self.retryable = retryable
        self.retry_after = retry_after
