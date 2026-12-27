"""Live runner for nile-steady-perps (paper only, single cycle)."""

import json
import os
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, List

from strategy import (
    SYMBOLS,
    COIN,
    is_perp_symbol,
    portfolio_targets,
    plan_orders,
    format_qty,
)

HL_INFO = "https://api.hyperliquid.xyz/info"
DEFAULT_API = "https://api.predicted.gg"
MIN_INTERVAL_HOURS = 2.0
PAPER_START_EQUITY = 100000.0


def make_client_order_id(commit8: str, seq: int) -> str:
    if not isinstance(commit8, str) or len(commit8) != 8:
        raise ValueError("commit8 must be 8 chars")
    if any(c not in "0123456789abcdef" for c in commit8):
        raise ValueError("commit8 must be lowercase hex")
    return f"mf1.{commit8}.{seq}"


def equity_halt(equity: float) -> bool:
    if equity is None:
        return True
    if equity <= 0:
        return True
    if equity < 50000.0:
        return True
    return False


def _env(name: str, default: str = None, required: bool = False) -> str:
    v = os.environ.get(name, default)
    if required and not v:
        raise ValueError(f"missing required env: {name}")
    return v


import urllib.error
from http.client import RemoteDisconnected


def _http(method: str, url: str, headers=None, data=None, timeout=30):
    req = urllib.request.Request(url, data=data, method=method)
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    if data is not None and "Content-Type" not in (headers or {}):
        req.add_header("Content-Type", "application/json")
    last = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="replace") if hasattr(e, "read") else ""
            raise RuntimeError(f"HTTP {e.code}: {body[:400]}")
        except (RemoteDisconnected, urllib.error.URLError, ConnectionError) as e:
            last = e
            if attempt < 2:
                time.sleep(1 if attempt == 0 else 2)
            continue
    raise last


def _hl_candles(coin: str, hours: int = 96) -> List[float]:
    now_ms = int(time.time() * 1000)
    start_ms = now_ms - hours * 3600 * 1000
    payload = {"type": "candleSnapshot", "req": {"coin": coin, "interval": "1h", "startTime": start_ms, "endTime": now_ms}}
    data = json.dumps(payload).encode()
    status, body = _http("POST", HL_INFO, headers={"User-Agent": "nile-steady-perps/1.0"}, data=data)
    candles = json.loads(body)
    closes = [float(c["c"]) for c in candles]
    return closes


def _state_path() -> Path:
    p = os.environ.get("BOT_STATE", os.path.expanduser("~/.local/state/nile-steady-perps/state.json"))
    return Path(p)


def _load_state() -> dict:
    p = _state_path()
    if not p.exists():
        return {"peak_equity": 0.0, "last_run_ts": 0, "runs": 0}
    try:
        return json.loads(p.read_text())
    except Exception:
        return {"peak_equity": 0.0, "last_run_ts": 0, "runs": 0}


def _save_state(state: dict) -> None:
    p = _state_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(state))


def run_cycle() -> int:
    dry_run = os.environ.get("DRY_RUN") == "1"
    commit8 = os.environ.get("RACE_COMMIT8")
    if not commit8 or len(commit8) != 8 or any(c not in "0123456789abcdef" for c in commit8):
        raise ValueError("RACE_COMMIT8 must be exactly 8 lowercase hex chars")
    api_url = os.environ.get("PREDICTED_API_URL", DEFAULT_API).rstrip("/")
    if not dry_run:
        api_key = os.environ.get("CT_API_KEY")
        if not api_key:
            raise ValueError("CT_API_KEY required unless DRY_RUN=1")
    else:
        api_key = os.environ.get("CT_API_KEY")

    # min interval guard
    state = _load_state()
    force = os.environ.get("FORCE") == "1"
    now = time.time()
    if not force and state.get("last_run_ts", 0) and (now - state["last_run_ts"]) < MIN_INTERVAL_HOURS * 3600:
        print(f"skip: last run {int(now - state['last_run_ts'])}s ago (<2h), set FORCE=1 to bypass")
        return 0

    if dry_run and not api_key:
        equity = 100000.0
        positions = {}
    else:
        equity, positions = _fetch_account(api_url, api_key)

    if equity_halt(equity):
        print(f"HALT: equity={equity} below catastrophe guard; placing no orders")
        return 0

    # fetch prices/history
    closes_by_symbol = {}
    prices = {}
    for sym in SYMBOLS:
        coin = COIN[sym]
        closes = _hl_candles(coin)
        closes_by_symbol[sym] = closes
        prices[sym] = closes[-1] if closes else 0.0

    peak = max(state.get("peak_equity", 0.0), equity)
    targets = portfolio_targets(equity, closes_by_symbol, peak)
    positions_qty = parse_positions(positions)
    orders = plan_orders(equity, positions_qty, prices, targets)

    # cap orders per run at 3 (one per symbol)
    orders = orders[:3]

    seq_base = int(time.time()) * 10
    for idx, o in enumerate(orders):
        if not is_perp_symbol(o["symbol"]):
            continue
        coi = make_client_order_id(commit8, seq_base + idx)
        payload = {
            "client_order_id": coi,
            "symbol": o["symbol"],
            "asset_class": "crypto",
            "side": o["side"],
            "type": "market",
"qty": format_qty(o["qty"], o["symbol"]),
            "time_in_force": "gtc",
        }
        if dry_run:
            print(json.dumps({"planned": payload}))
            continue
        try:
            status, body = _http("POST", f"{api_url}/v1/orders", headers={"Authorization": f"Bearer {api_key}", "User-Agent": "nile-steady-perps/1.0"}, data=json.dumps(payload).encode())
            resp = json.loads(body)
            order = resp.get("order", {})
            receipt = resp.get("receipt", {})
            print(json.dumps({"symbol": o["symbol"], "side": o["side"], "qty": format_qty(o["qty"], o["symbol"]), "client_order_id": coi, "status": order.get("status") or receipt.get("status"), "filled_qty": order.get("filled_qty") or receipt.get("filled_qty")}))
        except Exception as e:
            print(json.dumps({"symbol": o["symbol"], "side": o["side"], "qty": format_qty(o["qty"], o["symbol"]), "client_order_id": coi, "error": str(e)[:500]}))

    if not dry_run:
        state["peak_equity"] = max(state.get("peak_equity", 0.0), equity)
        state["last_run_ts"] = now
        state["runs"] = state.get("runs", 0) + 1
        _save_state(state)
    return 0


def parse_positions(items) -> dict:
    result = {}
    if not isinstance(items, list):
        if isinstance(items, dict):
            items = items.get("items", items.get("positions", []))
        else:
            items = []
    if not isinstance(items, list):
        return result
    for p in items:
        if not isinstance(p, dict):
            continue
        sym = p.get("symbol")
        if not sym:
            continue
        qty_raw = p.get("qty", 0)
        try:
            qty = float(qty_raw)
        except (TypeError, ValueError):
            continue
        result[sym] = qty
    return result


def _fetch_account(api_url: str, api_key: str) -> tuple:
    headers = {"Authorization": f"Bearer {api_key}", "User-Agent": "nile-steady-perps/1.0"}
    s1, b1 = _http("GET", f"{api_url}/v1/account", headers=headers)
    acct = json.loads(b1)
    equity = float(acct.get("equity", acct.get("balance", 0)))
    s2, b2 = _http("GET", f"{api_url}/v1/positions", headers=headers)
    pos_resp = json.loads(b2)
    items = pos_resp if isinstance(pos_resp, list) else pos_resp.get("items", pos_resp.get("positions", []))
    return equity, items


def main() -> int:
    try:
        return run_cycle()
    except Exception as e:
        print(f"error: {e}", flush=True)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
