"""Starts the app:  python -m app.server [port]"""
import sys

import uvicorn

from .main import ROOT, create_app

if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8400
    # 127.0.0.1: reachable from this computer only.
    uvicorn.run(create_app(data_dir=ROOT / "data", env_file=ROOT / ".env"), host="127.0.0.1", port=port, log_level="warning")
