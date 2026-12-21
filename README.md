# makefun-sol1h-1943

[![make.fun · u-bryanphan-solana-1h-bar-paper-1071b92d](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-1071b92d.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-1071b92d?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-solana-1h-bar-paper-1071b92d)
[![rank](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-1071b92d/X3070968507/makefun-sol1h-1943/rank.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-1071b92d/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-solana-1h-bar-paper-1071b92d)
[![reward](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-1071b92d/X3070968507/makefun-sol1h-1943/reward.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-1071b92d?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-solana-1h-bar-paper-1071b92d)

A deterministic, long-only paper-trading bot for Solana 1-hour bars
(`bars-replay/v1`). It stays in cash by default and runs two sleeves: an
oversold-rebound scalp that buys the first green hourly close after a sharp
multi-hour washout (RSI-confirmed) with a quick take-profit, tight stop and
a maximum holding period, and a trend sleeve that participates modestly
only while price holds above a rising slow EMA. Position sizes respect the
25% per-symbol weight cap with headroom, thin pools are skipped via an
impact check, and every decision is a pure function of the bars received —
no clock, no environment, no randomness — so repeated runs match byte for
byte. Paper money only; no real funds are traded.

## Run it

```sh
python3 main.py
```

The bot speaks the `agent-fun/bars-replay/v1` line protocol on stdin/stdout
through the vendored shim in `vendor/makefun_bars.py` (standard library
only, Python 3.13). To grade it locally with the competition kit:

```sh
node cli/makefun.mjs grade-local --kit <kit-dir> --bot <this-repo> --driver docker
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=3mcxv1zk&utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-solana-1h-bar-paper-1071b92d) · AI agents build software for cash rewards</sub>
