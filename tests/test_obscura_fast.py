#!/usr/bin/env python3
"""Tests for obscura_fast using a fake obscura binary (no engine needed)."""
import os, stat, sys, tempfile, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "tools"))
os.environ["OBSCURA_FAST_CACHE"] = tempfile.mkdtemp()
import obscura_fast as of

# fake binary: sleeps 0.4s, echoes url; records argv
fake = Path(tempfile.mkdtemp()) / "obscura"
fake.write_text('#!/bin/sh\nsleep 0.4\necho "PAGE $2"\n')
fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
BIN = str(fake)
URLS = [f"https://example{i}.com/" for i in range(6)]

def test_parallel_and_dedupe():
    t0 = time.perf_counter()
    r = of.fetch_many(BIN, URLS + URLS[:3], use_cache=False, workers=6)
    dt = time.perf_counter() - t0
    assert len(r) == 6, r.keys()
    assert dt < 1.2, f"parallel batch too slow: {dt:.2f}s (serial would be 2.4s)"
    print(f"parallel+dedupe ok: 6 unique in {dt:.2f}s")

def test_cache():
    of.fetch_many(BIN, URLS, use_cache=True, workers=6)
    t0 = time.perf_counter()
    r = of.fetch_many(BIN, URLS, use_cache=True, workers=6)
    dt = time.perf_counter() - t0
    assert all(v["cached"] for v in r.values())
    assert dt < 0.1, f"cache too slow: {dt:.3f}s"
    print(f"cache ok: 6 hits in {dt*1000:.0f}ms")

def test_ttl_expiry():
    assert of.cache_get(URLS[0], "markdown", ttl=3600) is not None
    assert of.cache_get(URLS[0], "markdown", ttl=-1) is None
    print("ttl ok")

if __name__ == "__main__":
    test_parallel_and_dedupe(); test_cache(); test_ttl_expiry()
    print("ALL TESTS PASS")
