# Strategy

The score is the final BTC multiplied by one minus the worst drawdown of the equity curve, so this bot's first
job is not to lose. It trades ETH, SOL and RAY against BTC on 15-minute candles, pays 0.3% on every fill, and can
only trade in steps of 20% to 100% of total holdings — so it trades rarely, only on a confirmed trend, in
moderate size, and it stops opening positions early once it is behind.

## Rules it follows

Per asset, from that asset's own closes:

- **Momentum.** The close versus the close 32 candles (8 hours) ago; a slow check compares against the close
  128 candles (32 hours) ago.
- **Entry.** Momentum above +1% with the slow check not negative: buy 30% of total holdings. The slow check
  is mandatory, not a formality: it needs 128 candles of the asset's own history, and until it can be computed
  the asset is not bought at all. An early fast signal with no long trend behind it is exactly the false
  breakout this bot exists to avoid, so no position is ever opened on the fast signal alone. One position per
  asset. If the BTC balance cannot fund the full 30% (a waiting buy's spend counts against the balance), the
  size is cut to what the balance covers; below the 20% minimum no order is sent.
- **Exit.** Sell the whole position when momentum falls to 0% or below, or when the close drops 3.5% under the
  highest close since entry. After an exit the asset rests for 32 candles before it can be bought again, which
  keeps the bot from churning in chop at 0.3% a side.
- **Bleed guard.** Once total holdings fall under 0.988 BTC, no new position is opened. Open positions are
  still managed by the exit rules. A string of false breakouts therefore costs at most about 1.2 percent
  before the bot stands aside — deep enough that one early loser does not end the whole run, shallow enough
  that a bad market cannot bleed it dry.
- **Drawdown guard.** At a 5% fall from the equity peak, everything is sold and trading stops for the rest of
  the run.
- **Fallback.** If no trade of its own has filled by candle 235, it buys 20% of whichever asset's momentum is
  least weak and sells it 6 candles later, so the entry always holds the one filled trade the ranking requires.
  In a flat market this round trip costs about a quarter of a percent.

## Bookkeeping

The bot keeps the ledger the way the replay does. It settles an order when the asset's next candle arrives — a
fill at that candle's open when it is the very next step, a rejection when the asset skipped a step — values
positions at the latest closes, and counts a waiting buy's spend against the BTC balance before sizing the
next buy. The orders it sends are therefore the orders the replay can fill, and its equity and drawdown
estimates are the replay's own numbers, one candle early at most.

## What it gives up

It is long-only and slow by design: it misses the first percent of every move, sits out downtrends entirely,
waits out the first 32 hours of every window before it can buy anything at all, and in a three-day chop it
finishes a little under 1 BTC (the bleed guard caps the damage near 1.2 percent
plus whatever an open position gives back). It is built for the windows where a trend actually runs: there it
rides all three assets at 30% each while the trailing exits and the drawdown multiplier keep the worst dip
shallow.

On the kit's practice window (2026-12-01 to 2026-12-04) it finishes with 1.0613 BTC, a worst drawdown of
1.77%, 6 filled trades, and a score of 1.0425 BTC.
