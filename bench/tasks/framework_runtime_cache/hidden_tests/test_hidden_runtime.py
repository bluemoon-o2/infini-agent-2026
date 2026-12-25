import pytest

from miniruntime import KVCache, Request, Runtime, RuntimeConfig, Scheduler


def test_lru_eviction_and_touch():
    cache = KVCache(2)
    cache.put("a", 1)
    cache.put("b", 2)
    assert cache.get("a") == 1  # a becomes most recently used
    cache.put("c", 3)  # evicts b
    assert cache.get("b") is None
    assert cache.get("a") == 1
    assert cache.get("c") == 3
    stats = cache.stats()
    assert stats["evictions"] == 1 and stats["size"] == 2


def test_put_existing_does_not_evict():
    cache = KVCache(2)
    cache.put("a", 1)
    cache.put("b", 2)
    cache.put("a", 10)
    stats = cache.stats()
    assert stats["evictions"] == 0 and stats["size"] == 2
    assert cache.get("a") == 10


def test_cache_capacity_validation():
    with pytest.raises(ValueError):
        KVCache(0)
    with pytest.raises(ValueError):
        KVCache(-1)


def test_scheduler_priority_then_fifo():
    scheduler = Scheduler(2)
    scheduler.submit(Request("low", "p", priority=1))
    scheduler.submit(Request("high1", "p", priority=5))
    scheduler.submit(Request("high2", "p", priority=5))
    scheduler.submit(Request("mid", "p", priority=3))
    assert [r.request_id for r in scheduler.next_batch()] == ["high1", "high2"]
    assert [r.request_id for r in scheduler.next_batch()] == ["mid", "low"]
    assert scheduler.next_batch() == []


def test_scheduler_duplicate_still_rejected():
    scheduler = Scheduler(1)
    scheduler.submit(Request("x", "p"))
    with pytest.raises(ValueError):
        scheduler.submit(Request("x", "q"))


def test_runtime_priority_lru_integration():
    runtime = Runtime(RuntimeConfig(max_batch_size=1, cache_capacity=2))
    runtime.submit("a", "pa", priority=1)
    runtime.submit("b", "pb", priority=9)
    assert runtime.step() == [("b", "result:pb")]
    runtime.submit("c", "pc", priority=0)
    assert runtime.step() == [("a", "result:pa")]
    runtime.submit("d", "pc", priority=0)  # pc cached from step2? no, c not run yet
    assert runtime.stats()["pending"] == 2
    # fill order: pb, pa; then c (evict pb), then d reuses pc
    assert runtime.step() == [("c", "result:pc")]
    assert runtime.step() == [("d", "result:pc")]
    stats = runtime.stats()
    assert stats["compute_calls"] == 3
    assert stats["cache"]["hits"] >= 1
    assert stats["cache"]["evictions"] >= 1
