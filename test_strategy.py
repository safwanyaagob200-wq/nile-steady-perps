import unittest
import os
import tempfile
import json
from pathlib import Path

from strategy import (
    SYMBOLS, COIN, is_perp_symbol, ema, daily_volatility, trend_signal,
    symbol_target_frac, drawdown_factor, portfolio_targets, plan_orders,
    format_qty, targets_are_flat,
)


class TestStrategy(unittest.TestCase):
    def test_ema_known(self):
        vals = [10, 11, 12, 13, 14]
        r = ema(vals, 5)
        self.assertTrue(r > 10)
        self.assertRaises(ValueError, ema, [], 5)

    def test_is_perp(self):
        self.assertTrue(is_perp_symbol("BTC-PERP.HYPERLIQUID"))
        self.assertFalse(is_perp_symbol("BTC-USD"))
        self.assertFalse(is_perp_symbol("BTC-PERP"))

    def test_trend_long_short_flat_short(self):
        rising = [100 + i * 0.5 for i in range(48)]
        d, s = trend_signal(rising)
        self.assertEqual(d, 1)
        self.assertGreater(s, 0)
        self.assertEqual(trend_signal([1, 2, 3]), (0, 0.0))
        closes = [100.0] * 48
        d2, s2 = trend_signal(closes)
        self.assertEqual(d2, 0)
        self.assertEqual(s2, 0.0)

    def test_vol_scaling(self):
        import random
        random.seed(1)
        closes = [100.0]
        for _ in range(47):
            closes.append(closes[-1] * (1 + random.uniform(-0.05, 0.05)))
        f = symbol_target_frac(closes)
        self.assertTrue(abs(f) <= 0.12)

    def test_per_symbol_cap(self):
        rising = [100 + i * 5 for i in range(48)]
        f = symbol_target_frac(rising)
        self.assertLessEqual(abs(f), 0.12)

    def test_gross_cap(self):
        closes = {s: [100 + i for i in range(48)] for s in SYMBOLS}
        t = portfolio_targets(100000, closes, 100000)
        gross = sum(abs(v) for v in t.values())
        self.assertLessEqual(gross, 30000 + 1e-6)

    def test_drawdown_tiers(self):
        self.assertEqual(drawdown_factor(100000, 100000), 1.0)
        self.assertEqual(drawdown_factor(98000, 100000), 0.5)
        self.assertEqual(drawdown_factor(90000, 100000), 0.0)
        self.assertEqual(drawdown_factor(100, 0), 1.0)

    def test_plan_orders_band_and_step(self):
        targets = {s: 50000 for s in SYMBOLS}
        positions = {s: 0 for s in SYMBOLS}
        prices = {s: 100.0 for s in SYMBOLS}
        orders = plan_orders(100000, positions, prices, targets)
        for o in orders:
            self.assertLessEqual(o["notional_usd"], 1500 + 1e-6)
        targets2 = {s: 100 for s in SYMBOLS}
        orders2 = plan_orders(100000, {s: 0 for s in SYMBOLS}, prices, targets2)
        self.assertEqual(orders2, [])

    def test_plan_orders_sell(self):
        targets = {s: -50000 for s in SYMBOLS}
        positions = {s: 10 for s in SYMBOLS}
        prices = {s: 100.0 for s in SYMBOLS}
        orders = plan_orders(100000, positions, prices, targets)
        self.assertTrue(all(o["side"] == "sell" for o in orders))

    def test_format_qty(self):
        self.assertEqual(format_qty(0), "0")
        self.assertEqual(format_qty(1.23456789), "1.234568")
        self.assertNotIn("e", format_qty(0.000001).lower())

    def test_targets_are_flat(self):
        self.assertTrue(targets_are_flat({"a": 0.0, "b": 1e-12}))
        self.assertFalse(targets_are_flat({"a": 5.0}))

    def test_plan_orders_nonpositive_equity(self):
        targets = {s: 50000 for s in SYMBOLS}
        positions = {s: 0 for s in SYMBOLS}
        prices = {s: 100.0 for s in SYMBOLS}
        self.assertEqual(plan_orders(0, positions, prices, targets), [])
        self.assertEqual(plan_orders(-5, positions, prices, targets), [])
        targets = {s: 100 for s in SYMBOLS}
        positions = {s: 0 for s in SYMBOLS}
        prices = {s: 100.0 for s in SYMBOLS}
        orders = plan_orders(100000, positions, prices, targets)
        self.assertEqual(orders, [])


if __name__ == "__main__":
    unittest.main()
