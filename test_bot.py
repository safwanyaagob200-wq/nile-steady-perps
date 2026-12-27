import unittest
import os
import tempfile
import json
from pathlib import Path
from unittest import mock

from bot import make_client_order_id, equity_halt, parse_positions, _fetch_account, run_cycle
import main as mainmod
from bind import compute_bind_nonce


class TestBot(unittest.TestCase):
    def test_make_client_order_id(self):
        self.assertEqual(make_client_order_id("abcdef12", 5), "mf1.abcdef12.5")
        self.assertRaises(ValueError, make_client_order_id, "ABC", 1)
        self.assertRaises(ValueError, make_client_order_id, "ABCDEFGH", 1)

    def test_equity_halt(self):
        self.assertTrue(equity_halt(0))
        self.assertTrue(equity_halt(-1))
        self.assertTrue(equity_halt(40000))
        self.assertFalse(equity_halt(100000))

    def test_main_copy(self):
        with tempfile.TemporaryDirectory() as botdir, tempfile.TemporaryDirectory() as outdir:
            os.environ["MAKEFUN_BOT_DIR"] = botdir
            os.environ["MAKEFUN_OUTPUT_DIR"] = outdir
            (Path(botdir) / "PREDICTED.json").write_text(json.dumps({"handle": "h", "order": {}, "receipt": {}}))
            self.assertEqual(mainmod.main(), 0)
            self.assertTrue((Path(outdir) / "PREDICTED.json").exists())

    def test_parse_positions(self):
        items = [
            {"symbol": "BTC-PERP.HYPERLIQUID", "qty": "1.5"},
            {"symbol": "ETH-PERP.HYPERLIQUID", "qty": "-2.25"},
            {"symbol": "BAD", "qty": "x"},
            "garbage",
        ]
        res = parse_positions(items)
        self.assertEqual(res["BTC-PERP.HYPERLIQUID"], 1.5)
        self.assertEqual(res["ETH-PERP.HYPERLIQUID"], -2.25)
        self.assertNotIn("BAD", res)

    def test_fetch_account(self):
        responses = [
            (200, json.dumps({"equity": "100000"})),
            (200, json.dumps({"items": [{"symbol": "BTC-PERP.HYPERLIQUID", "qty": "0.5"}]})),
        ]
        with mock.patch("bot._http", side_effect=responses) as m:
            equity, items = _fetch_account("https://api.predicted.gg", "test-key")
        self.assertEqual(equity, 100000.0)
        self.assertEqual(items, [{"symbol": "BTC-PERP.HYPERLIQUID", "qty": "0.5"}])
        self.assertEqual(m.call_args_list[0][0][0], "GET")
        self.assertTrue(m.call_args_list[0][0][1].endswith("/v1/account"))
        self.assertEqual(m.call_args_list[1][0][0], "GET")
        self.assertTrue(m.call_args_list[1][0][1].endswith("/v1/positions"))

    def test_run_cycle_dry_run_with_key(self):
        with tempfile.TemporaryDirectory() as state_dir:
            state_path = Path(state_dir) / "state.json"
            calls = []

            def fake_http(method, url, headers=None, data=None, timeout=30):
                calls.append((method, url))
                if url.endswith("/v1/account"):
                    return 200, json.dumps({"equity": "100000"})
                if url.endswith("/v1/positions"):
                    return 200, json.dumps({"items": [{"symbol": "BTC-PERP.HYPERLIQUID", "qty": "0.5"}]})
                return 200, "{}"

            env = {
                "DRY_RUN": "1",
                "CT_API_KEY": "test-key",
                "RACE_COMMIT8": "abcdef12",
                "BOT_STATE": str(state_path),
            }
            with mock.patch.dict(os.environ, env, clear=False), \
                 mock.patch("bot._http", side_effect=fake_http), \
                 mock.patch("bot._hl_candles", return_value=[100.0 + i for i in range(96)]):
                rc = run_cycle()
            self.assertEqual(rc, 0)
            self.assertFalse(any(m == "POST" and "/v1/orders" in u for m, u in calls))

    def test_main_invalid_json(self):
        with tempfile.TemporaryDirectory() as botdir, tempfile.TemporaryDirectory() as outdir:
            os.environ["MAKEFUN_BOT_DIR"] = botdir
            os.environ["MAKEFUN_OUTPUT_DIR"] = outdir
            (Path(botdir) / "PREDICTED.json").write_text("{bad json")
            self.assertEqual(mainmod.main(), 1)

    def test_main_missing(self):
        with tempfile.TemporaryDirectory() as botdir, tempfile.TemporaryDirectory() as outdir:
            os.environ["MAKEFUN_BOT_DIR"] = botdir
            os.environ["MAKEFUN_OUTPUT_DIR"] = outdir
            self.assertEqual(mainmod.main(), 1)


class TestBind(unittest.TestCase):
    def test_nonce_format_determinism(self):
        n1 = compute_bind_nonce("slug", "acct", "agent")
        n2 = compute_bind_nonce("slug", "acct", "agent")
        self.assertEqual(n1, n2)
        import re
        self.assertRegex(n1, r"^mf1:[a-z2-7]{40}$")

    def test_nonce_known_vector(self):
        import hashlib, base64
        msg = b"makefun predicted bind v1\ns\na\nb"
        digest = hashlib.sha256(msg).digest()
        b32 = base64.b32encode(digest).decode().rstrip("=").lower()
        expected = "mf1:" + b32[:40]
        self.assertEqual(compute_bind_nonce("s", "a", "b"), expected)


if __name__ == "__main__":
    unittest.main()
