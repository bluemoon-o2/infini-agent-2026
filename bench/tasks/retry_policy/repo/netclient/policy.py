def delay_for(attempt, base_delay=0.5, max_delay=8.0, retry_after=None):
    if max_delay <= 0 or base_delay < 0:
        raise ValueError("invalid delay bounds")
    return base_delay
