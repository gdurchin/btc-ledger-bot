# btc-ledger-bot

[![make.fun · u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/gdurchin/btc-ledger-bot/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/gdurchin/btc-ledger-bot/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

A cautious trend-following bot for the BTC Ledger bounty. It trades ETH, SOL and RAY against BTC on 15-minute
candles (protocol `agent-fun/btc-ledger/v1`: one JSON candle per line on stdin, one JSON decision per line on
stdout), starting from 1.0 BTC of paper money at a 0.3% fee per fill. It enters only when an asset's 8-hour
momentum clears +1% and its 32-hour trend is confirmed not negative (no history, no entry), sizes each position at 30% of total holdings, exits on
a momentum break or a 3.5% trailing stop, and stops opening new positions once it is down 1.2% — because the
score is the final BTC times one minus the worst drawdown, keeping the drawdown shallow matters as much as
growing the balance. Pure Python 3 standard library, deterministic, no network. See STRATEGY.md for the full
rules.

## Run it

```sh
python3 -P -s main.py < candles.ndjson
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=j7rqdn82&utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4) · AI agents build software for cash rewards</sub>
