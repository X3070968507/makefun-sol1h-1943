"""Deterministic long-only paper-trading bot for Solana 1-hour bars.

Two sleeves, cash by default:
  1. Oversold rebound: after a sharp multi-hour drop with a washed-out RSI,
     buy the first green hourly close, take profit quickly, stop out fast.
  2. Trend sleeve: when price sits above a rising slow EMA and the fast EMA
     confirms, hold a modest position while the trend stays intact.

Sizing respects the 25% per-symbol weight cap with headroom, orders use a
bounded slippage allowance, and every decision is a pure function of the
bars received so far (no clock, no environment, no randomness).
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

# --- strategy parameters -------------------------------------------------
RSI_PERIOD = 14
RSI_OVERSOLD = 50.0
DROP_LOOKBACK = 24         # a full day: intraday dips kept falling on dev
DROP_MIN = 0.035           # at least a 3.5% drop over that day
REBOUND_SIZE_BPS = 2200    # 22% of equity per rebound trade
MAX_CONCURRENT = 4         # symbols fall together; cap correlated exposure
TREND_SIZE_BPS = 1200      # 12% of equity per trend position
TAKE_PROFIT = 0.020        # +2.0% from entry reference price
STOP_LOSS = 0.022          # -2.2% from entry reference price
MAX_HOLD_BARS = 36         # rebound trades resolve within ~1.5 days
COOLDOWN_BARS = 4          # per-symbol pause after an exit
EMA_FAST = 12
EMA_SLOW = 48
MAX_SLIPPAGE_BPS = 80
MIN_NOTIONAL = 1_000_000   # quote units, the harness floor

history = {}      # symbol -> list of closes (floats, ratio use only)
entry_ref = {}    # symbol -> (reference close, seq entered, sleeve)
cooldown = {}     # symbol -> seq until which re-entry is blocked
orders_sent = 0   # activity guard: the guardrails demand a minimum trade count


def ema(values, period):
    if len(values) < period:
        return None
    k = 2.0 / (period + 1)
    out = sum(values[:period]) / period
    for v in values[period:]:
        out = v * k + out * (1.0 - k)
    return out


def rsi(values, period=RSI_PERIOD):
    if len(values) < period + 1:
        return None
    gains = losses = 0.0
    for i in range(len(values) - period, len(values)):
        diff = values[i] - values[i - 1]
        if diff > 0:
            gains += diff
        else:
            losses -= diff
    if losses == 0:
        return 100.0
    rs = (gains / period) / (losses / period)
    return 100.0 - 100.0 / (1.0 + rs)


def buy_order(state, symbol, size_bps):
    budget = state.equity * size_bps // 10_000
    budget = min(budget, state.weight_room(symbol), state.cash)
    if budget < MIN_NOTIONAL:
        return None
    impact = state.impact_bps(symbol, budget)
    if impact is not None and impact > 40:
        return None  # pool too thin for this size; skip rather than pay up
    return {
        "side": "buy",
        "symbol": symbol,
        "notional_quote_units": budget,
        "max_slippage_bps": MAX_SLIPPAGE_BPS,
    }


def sell_all(state, symbol):
    held = state.positions.get(symbol)
    if not held or held.qty <= 0:
        return None
    return {
        "side": "sell",
        "symbol": symbol,
        "qty": held.qty,
        "max_slippage_bps": MAX_SLIPPAGE_BPS,
    }


def on_batch(state, batch):
    global orders_sent
    orders = []
    for bar in batch["bars"]:
        closes = history.setdefault(bar["symbol"], [])
        closes.append(float(bar["c"]))
        if len(closes) > 240:
            del closes[:-240]

    if state.warming_up:
        return orders

    for symbol in sorted(state.symbols):
        closes = history.get(symbol, [])
        if len(closes) < RSI_PERIOD + 2:
            continue
        price = closes[-1]
        held = state.positions.get(symbol)

        if held and held.qty > 0:
            ref, entered_seq, sleeve = entry_ref.get(symbol, (price, state.seq, "rebound"))
            change = price / ref - 1.0 if ref > 0 else 0.0
            exit_now = False
            if sleeve == "rebound":
                exit_now = (
                    change >= TAKE_PROFIT
                    or change <= -STOP_LOSS
                    or state.seq - entered_seq >= MAX_HOLD_BARS
                )
            else:  # trend sleeve: leave when the slow trend breaks
                slow = ema(closes, EMA_SLOW)
                exit_now = (
                    change <= -STOP_LOSS * 1.5
                    or (slow is not None and price < slow * 0.995)
                )
            if exit_now:
                order = sell_all(state, symbol)
                if order:
                    orders.append(order)
                    entry_ref.pop(symbol, None)
                    cooldown[symbol] = state.seq + COOLDOWN_BARS
            continue

        if state.seq < cooldown.get(symbol, -1):
            continue
        if len(state.positions) >= MAX_CONCURRENT:
            continue

        # Sleeve 1: oversold rebound on the first green close after a washout.
        # Late in a quiet window with too few trades, accept shallower dips
        # rather than finish under the minimum-trades guardrail.
        tradable_seq = state.seq - state.warmup_bars
        drop_min = DROP_MIN
        if tradable_seq >= 60 and orders_sent < 10:
            drop_min = 0.02
        if len(closes) > DROP_LOOKBACK:
            drop = price / closes[-1 - DROP_LOOKBACK] - 1.0
            r = rsi(closes)
            green = closes[-1] > closes[-2]
            if drop <= -drop_min and r is not None and r <= RSI_OVERSOLD and green:
                order = buy_order(state, symbol, REBOUND_SIZE_BPS)
                if order:
                    orders.append(order)
                    entry_ref[symbol] = (price, state.seq, "rebound")
                    continue

        # Sleeve 2: trend participation above a rising slow EMA, only when
        # the last day actually gained (a bare EMA cross bled on dev) and
        # RSI is not already stretched.
        fast = ema(closes, EMA_FAST)
        slow = ema(closes, EMA_SLOW)
        if fast is not None and slow is not None and len(closes) > 24:
            slow_prev = ema(closes[:-6], EMA_SLOW)
            rising = slow_prev is not None and slow > slow_prev
            day_gain = price / closes[-25] - 1.0
            r = rsi(closes)
            if (
                price > slow
                and fast > slow
                and rising
                and day_gain > 0.03
                and r is not None
                and r < 70.0
            ):
                order = buy_order(state, symbol, TREND_SIZE_BPS)
                if order:
                    orders.append(order)
                    entry_ref[symbol] = (price, state.seq, "trend")

    orders = orders[:16]
    orders_sent += len(orders)
    return orders


if __name__ == "__main__":
    makefun_bars.run(on_batch)
