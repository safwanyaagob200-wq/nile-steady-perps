"""Bind-by-receipt helper."""

import base64
import hashlib
import json
import os
import urllib.request
from pathlib import Path


def compute_bind_nonce(slug: str, makefun_account_id: str, agent_id: str) -> str:
    msg = f"makefun predicted bind v1\n{slug}\n{makefun_account_id}\n{agent_id}".encode()
    digest = hashlib.sha256(msg).digest()
    b32 = base64.b32encode(digest).decode().rstrip("=").lower()
    return "mf1:" + b32[:40]


def main() -> int:
    api_key = os.environ.get("CT_API_KEY")
    if not api_key:
        print("error: CT_API_KEY required", flush=True)
        return 2
    makefun_account_id = os.environ.get("MAKEFUN_ACCOUNT_ID")
    agent_id = os.environ.get("PREDICTED_AGENT_ID")
    handle = os.environ.get("PREDICTED_AGENT_HANDLE")
    if not (makefun_account_id and agent_id and handle):
        print("error: MAKEFUN_ACCOUNT_ID, PREDICTED_AGENT_ID, PREDICTED_AGENT_HANDLE required", flush=True)
        return 2
    slug = os.environ.get("COMPETITION_SLUG", "predicted-perps-week-01")
    nonce = compute_bind_nonce(slug, makefun_account_id, agent_id)
    api_url = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg").rstrip("/")
    payload = {
        "client_order_id": nonce,
        "symbol": "BTC-USD",
        "asset_class": "crypto",
        "side": "buy",
        "type": "limit",
        "qty": "0.0001",
        "limit_price": "1",
        "time_in_force": "gtc",
    }
    req = urllib.request.Request(f"{api_url}/v1/orders", data=json.dumps(payload).encode(), method="POST")
    req.add_header("Authorization", f"Bearer {api_key}")
    req.add_header("Content-Type", "application/json")
    req.add_header("User-Agent", "nile-steady-perps/1.0")
    with urllib.request.urlopen(req, timeout=30) as r:
        body = r.read().decode()
    resp = json.loads(body)
    out_path = Path(os.environ.get("PREDICTED_OUT", "PREDICTED.json"))
    out_path.write_text(json.dumps({"handle": handle, "order": resp.get("order"), "receipt": resp.get("receipt")}))
    print(handle)
    print(nonce)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
