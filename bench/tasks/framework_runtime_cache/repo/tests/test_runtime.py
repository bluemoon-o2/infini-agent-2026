from miniruntime import KVCache, Request, Runtime, RuntimeConfig, Scheduler


def test_cache_basic_hit_miss():
    cache = KVCache(2)
    assert cache.get("a") is None
    cache.put("a", 1)
    assert cache.get("a") == 1
    stats = cache.stats()
    assert stats["hits"] == 1 and stats["misses"] == 1 and stats["size"] == 1


def test_scheduler_submit_and_batch_size():
    scheduler = Scheduler(2)
    scheduler.submit(Request("1", "p1"))
    scheduler.submit(Request("2", "p2"))
    scheduler.submit(Request("3", "p3"))
    batch = scheduler.next_batch()
    assert [r.request_id for r in batch] == ["1", "2"]
    assert scheduler.pending_count() == 1


def test_runtime_basic_and_cache_hit():
    runtime = Runtime(RuntimeConfig(max_batch_size=2, cache_capacity=2))
    runtime.submit("1", "hello")
    assert runtime.step() == [("1", "result:hello")]
    runtime.submit("2", "hello")
    assert runtime.step() == [("2", "result:hello")]
    assert runtime.stats()["compute_calls"] == 1
