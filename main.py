"""Sandbox entrypoint: copy PREDICTED.json to output dir."""

import json
import os
import shutil
import sys
from pathlib import Path


def main() -> int:
    src_dir = Path(os.environ.get("MAKEFUN_BOT_DIR", "/bot"))
    out_dir = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
    src = src_dir / "PREDICTED.json"
    if not src.exists():
        print(f"error: missing {src}", file=sys.stderr)
        return 1
    try:
        data = json.loads(src.read_text())
    except Exception as e:
        print(f"error: invalid JSON in {src}: {e}", file=sys.stderr)
        return 1
    if not isinstance(data, dict) or not all(k in data for k in ("handle", "order", "receipt")):
        print(f"error: invalid content in {src}: missing required keys", file=sys.stderr)
        return 1
    out_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, out_dir / "PREDICTED.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
