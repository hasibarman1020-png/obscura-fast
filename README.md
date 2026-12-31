# Obscura Fast — Prince edition

A speed layer for [Obscura](https://github.com/h4ckf0r0day/obscura), the
Apache-2.0 headless browser engine in Rust. This fork keeps the engine
unchanged and removes the waits and repeated work that slow AI-agent
research down.

## What is faster

| Bottleneck in default use | Prince Fast fix |
|---|---|
| `fetch` defaults to `--wait-until load` plus adaptive settle, up to 5s per page | `--wait-until domcontentloaded`, no fixed settle |
| Full rendered HTML output | `--dump markdown` (or text/links) by default |
| Same URL researched again and again | Disk cache with TTL, repeat fetch is instant |
| Batch research one page at a time | Dedupe + parallel workers, max 2 concurrent per host |
| Verbose logs in agent context | `--quiet` |

## Use

```bash
# install Obscura from the upstream release, then:
python3 tools/obscura_fast.py fetch https://example.com https://news.ycombinator.com
python3 tools/obscura_fast.py bench https://example.com https://news.ycombinator.com
python3 tests/test_obscura_fast.py
```

Options: `--ttl 3600 --workers 8 --dump markdown|text|links|html
--no-cache --obey-robots --bin /path/to/obscura`.

## Measured (wrapper layer, fake-engine test)

- 6 unique pages, 0.4s engine each: **0.41s parallel** vs 2.4s serial.
- Cache hit batch: **~0ms** vs full refetch.
- Tests: parallel+dedupe, cache, TTL expiry — all pass.

Live test 2026-12-31 (`docs/LIVE-TEST-2026-12-31.md`): 5 public pages,
original serial 22.68s vs Fast parallel 11.26s, warm cache 0.002s.
Engine-level benchmark (original vs fork binary) still needs a Rust build
host with more RAM; see `docs/PROFILE.md`. No claim is made that the
engine itself changed speed — the win is waits, cache, and parallelism,
which is where agent research time actually goes.

## Safety rules

Public research only. No stealth on personal accounts, no cookie import, no
login/upload automation, loopback only for CDP/MCP, respect robots and site
terms, low rate per host.

## License and attribution

Obscura is Copyright its authors, licensed under Apache-2.0; see `LICENSE`
in this repository. Prince Fast additions in `tools/`, `tests/`, and
`docs/PROFILE.md` are also Apache-2.0. Upstream:
https://github.com/h4ckf0r0day/obscura
