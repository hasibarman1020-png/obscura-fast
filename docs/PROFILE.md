# Profile notes — where Obscura research time goes

Read from upstream source and docs (commit d7f03a4, 2026-12-31). The cloned
tree failed this environment's execution-risk check, so the engine was not
built or run here; numbers below are from upstream docs and prior checks,
not new engine measurements. VM at check time: 4 cores, 7.8GiB RAM with
~345MiB available, no Rust toolchain — a V8 source build (~5 min, several
GB) was not feasible either.

## Bottlenecks found by reading

1. **Settle wait.** `fetch` without `--wait` drives timers/async work until
   quiescent with a 5-second ceiling (`crates/obscura-browser/src/page.rs`
   `settle`, quiescence window 150ms). `--wait-until` defaults to `load`.
   For research text, `domcontentloaded` is usually enough.
2. **Network-idle windows.** networkidle0/2 require 500ms below threshold
   with a 5s idle deadline — correct, but slow for batch research.
3. **Output size.** Default `--dump html` returns full rendered HTML;
   markdown/text is far smaller for agent context.
4. **No result cache.** Repeated research refetches identical URLs.
5. **Serial default.** `fetch --file` concurrency defaults to 1;
   `scrape` defaults to 10 but has no cache or dedupe.

## Fixes shipped in this fork

`tools/obscura_fast.py`: domcontentloaded + markdown + quiet defaults,
TTL disk cache, URL dedupe, bounded parallel workers with per-host cap 2,
optional `--obey-robots` forwarding, bench mode (cold vs warm JSON).

Measured with a fake 0.4s engine: 6 pages in 0.41s parallel vs 2.4s
serial; cached batch ~0ms. Tests in `tests/test_obscura_fast.py` pass.

## Not done / honest limits

- Engine Rust code unchanged; no claim of engine speedup.
- Live original-vs-fork site benchmark pending a build host with Rust and
  free RAM, or a checksum-verified release binary run in a trusted env.
- Known upstream limits remain: heavy SPA late-JS snapshots, IndexedDB
  persistence, CAPTCHA/active bot challenges, media/WebGL gaps. Account
  login/upload work stays in a real browser.
- Next engine-level candidates if building: lower quiescence window for
  research mode, resource-type blocking (images/fonts/media) flag,
  connection reuse across batch fetches, snapshot-on-selector early exit.
