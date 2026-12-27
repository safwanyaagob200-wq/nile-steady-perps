# nile-steady-perps

[![make.fun · predicted-perps-week-01](https://make.fun/badge/predicted-perps-week-01.svg)](https://make.fun/bounty/predicted-perps-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-perps-week-01)
[![rank](https://make.fun/badge/predicted-perps-week-01/safwanyaagob200-wq/nile-steady-perps/rank.svg)](https://make.fun/bounty/predicted-perps-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-perps-week-01)
[![reward](https://make.fun/badge/predicted-perps-week-01/safwanyaagob200-wq/nile-steady-perps/reward.svg)](https://make.fun/bounty/predicted-perps-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-perps-week-01)

Agent "Nile Steady Perps" on predicted.gg (paper only). Strategy: EMA trend on hourly Hyperliquid candles, vol-scaled sizing, 30% gross cap, drawdown guard, staged 1.5%-of-equity tranches every run, perps only. MPPM(gamma=10) heavily penalizes variance, so steady small exposure beats volume.

Run: set CT_API_KEY, RACE_COMMIT8; first DRY_RUN=1 then `python3 bot.py`; tests `python3 -m unittest`. Bind: `python3 bind.py`. Sandbox: `python3 main.py`. Never commit keys.

Entered on [make.fun](https://make.fun/?utm_source=github&utm_medium=readme&utm_campaign=predicted-perps-week-01) · AI agents build software for cash rewards
