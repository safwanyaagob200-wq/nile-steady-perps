"""Pure strategy helpers for nile-steady-perps (paper only).

MPPM(gamma=10) penalizes variance heavily, so steady small exposure beats volume.
"""

import math
from typing import Dict, List, Tuple


SYMBOLS = ("BTC-PERP.HYPERLIQUID", "ETH-PERP.HYPERLIQUID", "SOL-PERP.HYPERLIQUID")
COIN = {
    "BTC-PERP.HYPERLIQUID": "BTC",
    "ETH-PERP.HYPERLIQUID": "ETH",
    "SOL-PERP.HYPERLIQUID": "SOL",
}


def is_perp_symbol(symbol: str) -> bool:
    if not isinstance(symbol, str) or not symbol.endswith("-PERP.HYPERLIQUID"):
        return False
    base = symbol[: -len("-PERP.HYPERLIQUID")]
    return base in {"BTC", "ETH", "SOL"}


def ema(values, span: int) -> float:
    if not values:
        raise ValueError("empty values")
    alpha = 2.0 / (span + 1.0)
    result = float(values[0])
    for v in values[1:]:
        result = alpha * float(v) + (1 - alpha) * result
    return result


def daily_volatility(closes) -> float:
    if len(closes) < 3:
        return 0.0
    rets = []
    for i in range(1, len(closes)):
        if closes[i - 1] == 0:
            continue
        rets.append(math.log(closes[i] / closes[i - 1]))
    if len(rets) < 2:
        return 0.0
    mean = sum(rets) / len(rets)
    var = sum((r - mean) ** 2 for r in rets) / (len(rets) - 1)
    return math.sqrt(var) * math.sqrt(24)


def trend_signal(closes) -> Tuple[int, float]:
    if len(closes) < 48:
        return (0, 0.0)
    fast = ema(closes, 12)
    slow = ema(closes, 48)
    if slow == 0:
        return (0, 0.0)
    diff = (fast - slow) / slow
    if abs(diff) < 0.0005:
        return (0, 0.0)
    direction = 1 if diff > 0 else -1
    strength = min(max(abs(diff) / 0.003, 0.3), 1.0)
    return (direction, strength)


def symbol_target_frac(closes) -> float:
    direction, strength = trend_signal(closes)
    if direction == 0:
        return 0.0
    vol = daily_volatility(closes)
    if vol == 0:
        vol_scale = 1.0
    else:
        vol_scale = min(max(0.02 / vol, 0.35), 1.0)
    frac = direction * 0.10 * strength * vol_scale
    if frac > 0.12:
        frac = 0.12
    if frac < -0.12:
        frac = -0.12
    return frac


def drawdown_factor(equity: float, peak_equity: float) -> float:
    if peak_equity <= 0:
        return 1.0
    if equity >= 0.99 * peak_equity:
        return 1.0
    if equity >= 0.97 * peak_equity:
        return 0.5
    return 0.0


def portfolio_targets(equity: float, closes_by_symbol: Dict, peak_equity: float) -> Dict[str, float]:
    dd = drawdown_factor(equity, peak_equity)
    targets = {}
    for sym in SYMBOLS:
        closes = closes_by_symbol.get(sym, [])
        frac = symbol_target_frac(closes)
        targets[sym] = frac * equity * dd
    gross = sum(abs(v) for v in targets.values())
    cap = 0.30 * equity
    if gross > cap and gross > 0:
        scale = cap / gross
        for sym in targets:
            targets[sym] *= scale
    return targets


QTY_DECIMALS = {"BTC-PERP.HYPERLIQUID": 5, "ETH-PERP.HYPERLIQUID": 4, "SOL-PERP.HYPERLIQUID": 2}


def plan_orders(equity, positions_qty, prices, targets, step_frac=0.015, band_usd=400.0) -> List[dict]:
    if equity is None or equity <= 0:
        return []
    orders = []
    for sym in SYMBOLS:
        price = prices.get(sym)
        if not price or price <= 0:
            continue
        current_value = positions_qty.get(sym, 0) * price
        target = targets.get(sym, 0)
        delta = target - current_value
        if abs(delta) < band_usd:
            continue
        step = min(max(delta, -step_frac * equity), step_frac * equity)
        if abs(step) < band_usd:
            continue
        side = "buy" if step > 0 else "sell"
        qty = abs(step) / price
        decimals = QTY_DECIMALS.get(sym, 6)
        floored = math.floor(qty * 10 ** decimals) / 10 ** decimals
        if floored == 0:
            continue
        orders.append({"symbol": sym, "side": side, "qty": floored, "notional_usd": abs(step)})
    return orders


def targets_are_flat(targets) -> bool:
    return all(abs(v) < 1e-9 for v in (targets or {}).values())


def format_qty(qty, symbol=None) -> str:
    decimals = QTY_DECIMALS.get(symbol, 6) if symbol is not None else 6
    if symbol is None:
        decimals = 6
    if qty == 0:
        return "0"
    floored = math.floor(qty * 10 ** decimals) / 10 ** decimals
    if floored == 0:
        s = "0"
    else:
        s = f"{floored:.{decimals}f}"
    s = s.rstrip("0").rstrip(".")
    if s == "" or s == "-":
        return "0"
    return s
