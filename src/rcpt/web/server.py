"""`rcpt-server` entry point: run the web app for browsers on this machine or the network."""
from __future__ import annotations

import argparse
import os

import uvicorn


def main() -> None:
    parser = argparse.ArgumentParser(description="RCPT web server")
    parser.add_argument("--host", default="127.0.0.1", help="Bind address (use 0.0.0.0 to serve the network; put TLS in front)")
    parser.add_argument("--port", type=int, default=8470)
    args = parser.parse_args()
    # Behind a reverse proxy / Cloudflare Tunnel the TCP peer is the proxy, so lockouts and the security log would
    # all show the proxy's address. Trust X-Forwarded-For only from the proxies listed here (never "*" on an exposed port).
    trusted = os.environ.get("RCPT_TRUSTED_PROXIES", "127.0.0.1")
    uvicorn.run(
        "rcpt.web.app:create_app", factory=True, host=args.host, port=args.port, log_level="info",
        proxy_headers=True, forwarded_allow_ips=trusted,
    )


if __name__ == "__main__":
    main()
