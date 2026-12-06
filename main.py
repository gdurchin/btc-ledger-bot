# BTC Ledger bot: cautious trend following on ETH, SOL and RAY quoted in BTC (protocol agent-fun/btc-ledger/v1).
#
# One JSON candle line in on stdin, exactly one JSON decision line out on stdout, flushed before the next line is
# read; nothing else on either stream. Prices are integer strings in pBTC (10^-12 BTC) per whole unit. A decision
# buys or sells a whole percent (20 to 100) of total holdings and fills at that asset's next candle open, less a
# 0.3% fee. The score is the final BTC times one minus the worst drawdown of the equity curve, so this bot's first
# job is not to lose: it trades only a confirmed trend, in moderate size, and stops opening positions once it is
# down 1.2 percent. See STRATEGY.md for the full rules it follows.
#
# How it decides, per asset, from that asset's own closes:
#   - Momentum: the close versus the close 32 candles (8 hours) ago, with a slow check against the close 128
#     candles (32 hours) ago.
#   - Entry: momentum above +1% and the slow check not negative -> buy 30% of total holdings (less when the BTC
#     balance cannot fund 30%: the size is cut to what the balance covers, and no order is sent below the 20%
#     minimum). The slow check needs 128 candles of the asset's own history; until it can be computed the asset
#     is not bought at all, so no position is ever opened on the fast signal alone. One position per asset,
#     never two orders waiting on one asset.
#   - Exit: sell the whole position when momentum falls to 0% or below, or when the close drops 3.5% under the
#     highest close since entry. After an exit the asset rests for 32 candles before it can be bought again.
#   - Bleed guard: once total holdings fall under 0.988 BTC no new position is opened (open ones are still
#     managed). Drawdown guard: at a 5% fall from the equity peak everything is sold and trading stops.
#   - Fallback: if nothing has filled by candle 235, buy 20% of whichever asset's momentum is least weak and
#     sell it 6 candles later, so the entry always holds the one filled trade the ranking requires.
#
# The bot keeps the ledger itself, the way the replay does: it settles an order when the asset's next candle
# arrives (a fill at that candle's open when it is the very next step, a rejection when the asset skipped a
# step), values positions at the latest closes, and counts a waiting buy's spend against the BTC balance
# before sizing the next buy, so the orders it sends are the orders the replay can fill.
#
# Pure standard library, no randomness, no clock, no state beyond the lines it has read: the same candles give
# the same decisions on every run. Runs as `python3 -P -s main.py` with the repository mounted at /bot.

import json
import sys

PBTC = 10 ** 12
STEP_MS = 15 * 60_000

W = 32               # momentum lookback, candles (8 hours)
SLOW_W = 4 * W       # slow trend lookback, candles (32 hours)
ENTER = 0.01         # enter when momentum is above +1%
EXIT = 0.0           # exit when momentum falls to 0% or below
BUY_PCT = 30         # target buy size, percent of total holdings
STOP = 0.035         # exit when the close falls 3.5% under the best close since entry
COOLDOWN = 32        # candles an asset rests after an exit
BLEED = 0.012        # open nothing new once holdings fall under 1 - 1.2% of the start
GUARD_DD = 0.05      # sell everything and stop at a 5% drawdown from the equity peak
FALLBACK_STEP = 235  # if no trade has filled by this candle, force one small trade
FALLBACK_PCT = 20
FALLBACK_HOLD = 6

HOLD = '{"action":"hold"}'


def value(qty, price):
    """The pBTC a quantity is worth at a price: floor(qty * price / 10^12)."""
    return (qty * price) // PBTC


def after_fee(x):
    """What is left of an amount after the 0.3% fee: floor(x * 9970 / 10000)."""
    return (x * 9970) // 10000


class Bot:
    def __init__(self):
        # The ledger, tracked the way the replay keeps it.
        self.btc = PBTC
        self.qty = {}       # asset -> quantity held, in 10^-12 units
        self.latest = {}    # asset -> its latest close
        self.pending = {}   # asset -> (side, amount, decided t); a buy's amount is its spend, a sell's its quantity
        # The strategy's own notes.
        self.closes = {}    # asset -> its closes, in the order they arrived
        self.best_since = {}  # asset -> highest close since the open position was entered
        self.rest_until = {}  # asset -> first step index it may be bought again
        self.trades = 0     # filled trades of its own (the closing sale at the end is not one)
        self.peak = PBTC    # highest total holdings seen
        self.halted = False
        self.fallback = None  # (asset, step from which to sell it)

    # -- the ledger ---------------------------------------------------------

    def settle(self, asset, t, open_):
        """Settle the asset's waiting order on its new candle: filled at this open when this candle is the very
        next step after the decision, rejected when the asset skipped a step (the replay rejects it too)."""
        p = self.pending.pop(asset, None)
        if p is None:
            return
        side, amount, decided_t = p
        if t != decided_t + STEP_MS:
            return
        if side == "buy":
            q = (after_fee(amount) * PBTC) // open_
            if q > 0:
                self.btc -= amount
                self.qty[asset] = self.qty.get(asset, 0) + q
                self.trades += 1
        else:
            self.btc += after_fee(value(amount, open_))
            self.qty[asset] = self.qty.get(asset, 0) - amount
            self.trades += 1

    def equity(self):
        """Total holdings: the BTC balance plus every position at its latest close, no fee."""
        e = self.btc
        for a, q in self.qty.items():
            if q > 0 and a in self.latest:
                e += value(q, self.latest[a])
        return e

    def buy(self, asset, t, e, pct):
        """Send a buy of about pct of total holdings, cut to what the BTC balance less every waiting buy's
        spend can fund; nothing when even the 20% minimum does not fit."""
        free = self.btc - sum(p[1] for p in self.pending.values() if p[0] == "buy")
        cap = min((e * pct) // 100, free)
        send = min(pct, (cap * 100) // e) if e > 0 else 0
        while send >= 20 and (e * send) // 100 > cap:
            send -= 1
        if send < 20:
            return HOLD
        self.pending[asset] = ("buy", (e * send) // 100, t)
        return json.dumps({"action": "buy", "pct": send}, separators=(",", ":"))

    def sell_all(self, asset, t):
        """Send a sell of the whole position (a sell of 100% always closes it)."""
        self.pending[asset] = ("sell", self.qty.get(asset, 0), t)
        return '{"action":"sell","pct":100}'

    # -- the strategy ---------------------------------------------------------

    def decide(self, step, line):
        try:
            c = json.loads(line)
            asset, t = c["asset"], c["t"]
            open_, close = int(c["open"]), int(c["close"])
            if not isinstance(asset, str) or type(t) is not int:
                return HOLD
        except Exception:
            return HOLD
        self.settle(asset, t, open_)
        self.latest[asset] = close
        hist = self.closes.setdefault(asset, [])
        hist.append(close)
        qty = self.qty.get(asset, 0)
        if qty > 0 and close > self.best_since.get(asset, 0):
            self.best_since[asset] = close
        e = self.equity()
        if e > self.peak:
            self.peak = e

        if asset in self.pending:
            return HOLD

        # The fallback position is sold once its hold has passed.
        if self.fallback is not None and self.fallback[0] == asset:
            if qty > 0:
                if step >= self.fallback[1]:
                    self.fallback = None
                    return self.sell_all(asset, t)
            else:
                self.fallback = None

        if qty > 0:
            if self.halted or (self.peak - e) >= GUARD_DD * self.peak:
                self.halted = True
                return self.sell_all(asset, t)
            mom = close / hist[-1 - W] - 1.0 if len(hist) > W else None
            if mom is not None and mom <= EXIT:
                self.rest_until[asset] = step + COOLDOWN
                return self.sell_all(asset, t)
            best = self.best_since.get(asset)
            if best and close <= best * (1.0 - STOP):
                self.rest_until[asset] = step + COOLDOWN
                return self.sell_all(asset, t)
            return HOLD

        if self.halted:
            return HOLD
        if (self.peak - e) >= GUARD_DD * self.peak:
            self.halted = True
            return HOLD
        if step < self.rest_until.get(asset, -1):
            return HOLD
        if e < PBTC * (1.0 - BLEED):
            return HOLD
        if len(hist) > W:
            mom = close / hist[-1 - W] - 1.0
            slow = close / hist[-1 - SLOW_W] - 1.0 if len(hist) > SLOW_W else None
            if mom > ENTER and slow is not None and slow >= 0.0:
                self.best_since[asset] = close
                return self.buy(asset, t, e, BUY_PCT)
        if (self.trades == 0 and step >= FALLBACK_STEP and self.fallback is None
                and not any(p[0] == "buy" for p in self.pending.values())):
            best_asset, best_mom = None, None
            for a, h in self.closes.items():
                if len(h) > W:
                    m = self.latest[a] / h[-1 - W] - 1.0
                    if best_mom is None or m > best_mom:
                        best_asset, best_mom = a, m
            if asset == best_asset:
                self.fallback = (asset, step + FALLBACK_HOLD)
                self.best_since[asset] = close
                return self.buy(asset, t, e, FALLBACK_PCT)
        return HOLD


def main():
    """Answer every line on stdin (split on "\n" alone) with one decision line on stdout, flushed at once,
    until end of input, then exit."""
    bot = Bot()
    src = sys.stdin.buffer
    out = sys.stdout
    step_of_t = {}
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        step = -1
        try:
            head = json.loads(line)
            t = head.get("t") if isinstance(head, dict) else None
            if type(t) is int:
                if t not in step_of_t:
                    step_of_t[t] = len(step_of_t)
                step = step_of_t[t]
        except Exception:
            step = -1
        out.write(bot.decide(step, line) + "\n")
        out.flush()


main()
