#!/usr/bin/env python3
"""Obscura Fast - Prince edition wrapper.

Speed layer around the Obscura headless browser (Apache-2.0, h4ckf0r0day/obscura).
It does not modify or replace the engine. It removes the waits and repeated
work that make agent research slow:

1. Fast defaults: --wait-until domcontentloaded + --dump markdown + --quiet
   instead of load + adaptive settle (up to 5s) + full HTML.
2. Disk cache with TTL: repeat research on the same URL is instant.
3. Dedupe + parallel batch: duplicate URLs fetched once, unique URLs in
   parallel with a bounded worker pool.
4. Per-host politeness: at most 2 concurrent fetches per host, robots flag
   forwarded when requested. No stealth, no cookie import, no login use.

Usage:
  obscura_fast.py fetch URL [URL...] [--ttl 3600] [--workers 8]
                      [--dump markdown|text|links|html] [--no-cache]
                      [--bin /path/to/obscura] [--obey-robots]
  obscura_fast.py bench URL [URL...]   # cold vs cached timing, JSON out
"""
import argparse, concurrent.futures, hashlib, ipaddress, json, os, subprocess, sys, time
from pathlib import Path
from urllib.parse import urlparse

def validate_public_https(url):
    """Guard before --allow-private-network (needed where DNS maps public
    hosts to egress-proxy addresses): https only, no credentials, no IP
    literals, no localhost/.local/.internal/.lan, dotted public host."""
    p = urlparse(url)
    host = (p.hostname or "").lower()
    if p.scheme != "https" or not host or p.username or p.password:
        raise ValueError(f"REJECT (https public only, no credentials): {url}")
    if host == "localhost" or host.endswith((".local", ".internal", ".lan")):
        raise ValueError(f"REJECT private host: {url}")
    try:
        ipaddress.ip_address(host)
        raise ValueError(f"REJECT IP literal: {url}")
    except ValueError as e:
        if "REJECT" in str(e):
            raise
    if "." not in host:
        raise ValueError(f"REJECT non-public host: {url}")
    return url

CACHE_DIR = Path(os.environ.get("OBSCURA_FAST_CACHE",
                                Path.home() / ".cache" / "obscura-fast"))

def cache_path(url, dump):
    key = hashlib.sha256(f"{dump}\n{url}".encode()).hexdigest()
    return CACHE_DIR / f"{key}.json"

def cache_get(url, dump, ttl):
    p = cache_path(url, dump)
    try:
        data = json.loads(p.read_text())
    except Exception:
        return None
    if time.time() - data["fetched_at"] > ttl:
        return None
    return data["output"]

def cache_put(url, dump, output):
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    p = cache_path(url, dump)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps({"url": url, "dump": dump,
                               "fetched_at": time.time(), "output": output}))
    tmp.replace(p)

def run_obscura(binary, url, dump, timeout, obey_robots):
    validate_public_https(url)
    cmd = [binary, "--allow-private-network", "fetch", url, "--dump", dump,
           "--wait-until", "domcontentloaded",
           "--timeout", str(timeout), "--quiet"]
    if obey_robots:
        cmd.append("--obey-robots")
    t0 = time.perf_counter()
    proc = subprocess.run(cmd, capture_output=True, text=True,
                          timeout=timeout + 15)
    elapsed = time.perf_counter() - t0
    if proc.returncode != 0:
        raise RuntimeError(f"obscura failed for {url}: {proc.stderr.strip()[:300]}")
    return proc.stdout, elapsed

def fetch_many(binary, urls, dump="markdown", ttl=3600, workers=8,
               timeout=30, obey_robots=False, use_cache=True):
    """Return {url: {output, seconds, cached}} with dedupe + cache + parallel."""
    unique = list(dict.fromkeys(urls))          # dedupe, keep order
    results, todo = {}, []
    for url in unique:
        hit = cache_get(url, dump, ttl) if use_cache else None
        if hit is not None:
            results[url] = {"output": hit, "seconds": 0.0, "cached": True}
        else:
            todo.append(url)
    # per-host semaphore: polite, max 2 concurrent per host
    import threading
    host_locks = {}
    lock = threading.Lock()
    def host_sem(url):
        host = urlparse(url).netloc
        with lock:
            return host_locks.setdefault(host, threading.Semaphore(2))
    def job(url):
        t0 = time.perf_counter()
        try:
            with host_sem(url):
                out, secs = run_obscura(binary, url, dump, timeout, obey_robots)
        except Exception as e:  # one bad page must not kill the batch
            return url, {"output": "", "seconds": round(time.perf_counter() - t0, 3),
                         "cached": False, "error": str(e)[:300]}
        if use_cache and out.strip():
            cache_put(url, dump, out)
        return url, {"output": out, "seconds": round(secs, 3), "cached": False}
    if todo:
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
            for url, res in ex.map(job, todo):
                results[url] = res
    return {u: results[u] for u in unique}

def main(argv=None):
    ap = argparse.ArgumentParser(description="Obscura Fast (Prince edition)")
    ap.add_argument("command", choices=["fetch", "bench"])
    ap.add_argument("urls", nargs="+")
    ap.add_argument("--bin", default=os.environ.get("OBSCURA_BIN", "obscura"))
    ap.add_argument("--dump", default="markdown",
                    choices=["markdown", "text", "links", "html"])
    ap.add_argument("--ttl", type=int, default=3600)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--timeout", type=int, default=30)
    ap.add_argument("--no-cache", action="store_true")
    ap.add_argument("--obey-robots", action="store_true")
    a = ap.parse_args(argv)

    if a.command == "bench":
        t0 = time.perf_counter()
        cold = fetch_many(a.bin, a.urls, a.dump, a.ttl, a.workers,
                          a.timeout, a.obey_robots, use_cache=False)
        cold_s = time.perf_counter() - t0
        for u, r in cold.items():
            if r["output"].strip() and "error" not in r:
                cache_put(u, a.dump, r["output"])
        t0 = time.perf_counter()
        warm = fetch_many(a.bin, a.urls, a.dump, a.ttl, a.workers,
                          a.timeout, a.obey_robots, use_cache=True)
        warm_s = time.perf_counter() - t0
        print(json.dumps({
            "urls": len(a.urls), "unique": len(cold),
            "cold_seconds": round(cold_s, 3), "warm_seconds": round(warm_s, 3),
            "speedup": round(cold_s / warm_s, 1) if warm_s else None,
            "per_url": {u: r["seconds"] for u, r in cold.items()},
            "errors": {u: r["error"] for u, r in cold.items() if "error" in r},
            "bytes": {u: len(r["output"]) for u, r in cold.items()},
        }, indent=2))
        return 0

    results = fetch_many(a.bin, a.urls, a.dump, a.ttl, a.workers,
                         a.timeout, a.obey_robots, use_cache=not a.no_cache)
    failed = 0
    for url, r in results.items():
        print(f"<!-- {url} cached={r['cached']} seconds={r['seconds']} -->")
        if "error" in r:
            failed += 1
            print(f"ERROR: {r['error']}")
        else:
            print(r["output"])
    return 1 if failed else 0

if __name__ == "__main__":
    sys.exit(main())
